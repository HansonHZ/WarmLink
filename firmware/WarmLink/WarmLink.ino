/*
 * WarmLink — ESP32-S3 wireless transparent link
 * ---------------------------------------------
 * Board roles are symmetric:
 *
 *   PC A ── UART0 / native USB ── ESP32-S3 A  ~~ ESP-NOW ~~  ESP32-S3 B ── USB / UART0 ── PC B
 *
 * The sketch is deliberately dependency-free (no ArduinoJson) so it builds
 * with a stock Arduino-ESP32 3.x installation.  Every host frame is parsed,
 * CRC checked, and relayed as an opaque application payload.  Chat, terminal
 * bytes, file chunks and LLM messages all live in that payload — the firmware
 * does not need to understand them.
 *
 * Required Arduino IDE settings (Tools menu):
 *   Board            : ESP32S3 Dev Module
 *   USB CDC On Boot  : Enabled
 *   USB Mode         : Hardware CDC and JTAG   (or TinyUSB, both work)
 *   Flash Size       : match your board (4/8/16 MB)
 *   Upload Speed     : 921600
 *
 * Both boards must use the same pair code and the same Wi-Fi channel.
 */

#include <Arduino.h>
#include <math.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <esp_random.h>
#include <Preferences.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

#include "protocol.h"

#if !ARDUINO_USB_CDC_ON_BOOT
#error "WarmLink needs Tools -> USB CDC On Boot -> Enabled"
#endif

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

static const char *FW_VERSION = "1.0.9";
static const char *APP_NAME = "WarmLink";

static uint32_t crc32_update(uint32_t crc, const uint8_t *data, size_t len) {
  crc = ~crc;
  for (size_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (uint8_t bit = 0; bit < 8; bit++) {
      crc = (crc >> 1) ^ (0xEDB88320u & (uint32_t)(-(int32_t)(crc & 1)));
    }
  }
  return ~crc;
}

static uint32_t crc32_buf(const uint8_t *data, size_t len) {
  return crc32_update(0, data, len);
}

static uint16_t crc16_ccitt(const uint8_t *data, size_t len) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < len; i++) {
    crc ^= (uint16_t)data[i] << 8;
    for (uint8_t bit = 0; bit < 8; bit++) {
      crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
    }
  }
  return crc;
}

static uint32_t fnv1a_upper(const char *text) {
  uint32_t hash = 2166136261u;
  for (const char *p = text; *p; p++) {
    char c = *p;
    if (c >= 'a' && c <= 'z') c -= 32;
    hash ^= (uint8_t)c;
    hash *= 16777619u;
  }
  return hash;
}

static void derive_lmk(const char *code, uint8_t out[16]) {
  uint32_t state = fnv1a_upper(code) ^ 0x9E3779B9u;
  for (uint8_t i = 0; i < 16; i++) {
    state = state * 1664525u + 1013904223u;
    out[i] = (uint8_t)(state >> 24);
  }
}

static void mac_to_str(const uint8_t mac[6], char out[18]) {
  snprintf(out, 18, "%02X:%02X:%02X:%02X:%02X:%02X",
           mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
}

static int json_value_pos(const char *json, const char *key, const char **value) {
  char needle[48];
  snprintf(needle, sizeof(needle), "\"%s\"", key);
  const char *p = strstr(json, needle);
  if (!p) return 0;
  p += strlen(needle);
  while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
  if (*p != ':') return 0;
  p++;
  while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
  *value = p;
  return 1;
}

static bool json_get_string(const char *json, const char *key, char *out, size_t out_len) {
  const char *p = nullptr;
  if (!json_value_pos(json, key, &p) || *p != '"') return false;
  p++;
  size_t used = 0;
  while (*p && *p != '"') {
    char c = *p++;
    if (c == '\\') {
      char esc = *p++;
      switch (esc) {
        case 'n': c = '\n'; break;
        case 'r': c = '\r'; break;
        case 't': c = '\t'; break;
        case 'b': c = '\b'; break;
        case 'f': c = '\f'; break;
        case '"': c = '"'; break;
        case '\\': c = '\\'; break;
        case '/': c = '/'; break;
        default: c = esc; break;
      }
    }
    if (used + 1 < out_len) out[used++] = c;
  }
  out[used] = '\0';
  return true;
}

static bool json_get_long(const char *json, const char *key, long *out) {
  const char *p = nullptr;
  if (!json_value_pos(json, key, &p)) return false;
  char *end = nullptr;
  long value = strtol(p, &end, 10);
  if (end == p) return false;
  *out = value;
  return true;
}

static bool json_get_bool(const char *json, const char *key, bool *out) {
  const char *p = nullptr;
  if (!json_value_pos(json, key, &p)) return false;
  if (!strncmp(p, "true", 4)) { *out = true; return true; }
  if (!strncmp(p, "false", 5)) { *out = false; return true; }
  return false;
}

static void json_escape(const char *in, char *out, size_t out_len) {
  size_t used = 0;
  for (const char *p = in; *p && used + 2 < out_len; p++) {
    unsigned char c = (unsigned char)*p;
    if (c == '"' || c == '\\') {
      out[used++] = '\\';
      out[used++] = (char)c;
    } else if (c == '\n' || c == '\r' || c == '\t') {
      out[used++] = ' ';
    } else if (c < 0x20) {
      out[used++] = ' ';
    } else {
      out[used++] = (char)c;
    }
  }
  out[used] = '\0';
}

// ---------------------------------------------------------------------------
// Persistent configuration
// ---------------------------------------------------------------------------

static const char *DEFAULT_PAIR_CODE = "WARM-LINK";
static const uint8_t DEFAULT_CHANNEL = 6;

static Preferences prefs;
static char pairCode[33] = "WARM-LINK";
static uint8_t channel = DEFAULT_CHANNEL;
static uint32_t pairHash = 0;
static uint8_t lmk[16];
static char nickname[33] = "ESP32-S3";
static uint32_t sessionId = 0;
static uint8_t ownMac[6] = {0};
static bool radioReady = false;

static void normalize_pair_code(const char *input, char out[33]) {
  size_t used = 0;
  if (input) {
    while (*input && used + 1 < 33) {
      char c = *input++;
      if (c >= 'a' && c <= 'z') c -= 32;
      if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_') {
        out[used++] = c;
      }
    }
  }
  out[used] = '\0';
  if (used < 4) strncpy(out, DEFAULT_PAIR_CODE, 32), out[32] = '\0';
}

static void save_config() {
  prefs.putString("pair", pairCode);
  prefs.putUChar("chan", channel);
  prefs.putString("nick", nickname);
  prefs.putUInt("hash", pairHash);
}

static void load_config() {
  pairCode[0] = '\0';
  String stored = prefs.getString("pair", DEFAULT_PAIR_CODE);
  normalize_pair_code(stored.c_str(), pairCode);
  channel = prefs.getUChar("chan", DEFAULT_CHANNEL);
  if (channel < 1 || channel > 13) channel = DEFAULT_CHANNEL;
  String nick = prefs.getString("nick", "ESP32-S3");
  strncpy(nickname, nick.c_str(), sizeof(nickname) - 1);
  nickname[sizeof(nickname) - 1] = '\0';
  pairHash = fnv1a_upper(pairCode);
  derive_lmk(pairCode, lmk);
}

// ---------------------------------------------------------------------------
// Host link (UART0 + native USB CDC)
// ---------------------------------------------------------------------------

enum HostPort : uint8_t { PORT_UART = 0, PORT_USB = 1 };

struct HostFrame {
  uint8_t type;
  uint8_t flags;
  uint16_t seq;
  uint16_t len;
  uint8_t payload[HOST_MAX_PAYLOAD];
};

class HostParser {
 public:
  void reset() { length_ = 0; }
  void feed(const uint8_t *data, size_t n) {
    if (n >= sizeof(buffer_)) {
      memcpy(buffer_, data + n - sizeof(buffer_), sizeof(buffer_));
      length_ = sizeof(buffer_);
      return;
    }
    if (length_ + n > sizeof(buffer_)) {
      size_t drop = length_ + n - sizeof(buffer_);
      memmove(buffer_, buffer_ + drop, length_ - drop);
      length_ -= drop;
    }
    memcpy(buffer_ + length_, data, n);
    length_ += n;
  }

  bool next(HostFrame &out) {
    while (length_ >= 2) {
      size_t start = 0;
      while (start + 1 < length_ &&
             !(buffer_[start] == HOST_MAGIC_0 && buffer_[start + 1] == HOST_MAGIC_1)) {
        start++;
      }
      if (start + 1 >= length_) {
        if (length_ > 1) {
          buffer_[0] = buffer_[length_ - 1];
          length_ = 1;
        }
        return false;
      }
      if (start > 0) {
        memmove(buffer_, buffer_ + start, length_ - start);
        length_ -= start;
      }
      if (length_ < HOST_HEADER_LEN) return false;
      uint8_t version = buffer_[2];
      uint16_t payload_len = (uint16_t)buffer_[7] | ((uint16_t)buffer_[8] << 8);
      if (version != HOST_VERSION || payload_len > HOST_MAX_PAYLOAD) {
        memmove(buffer_, buffer_ + 1, length_ - 1);
        length_--;
        continue;
      }
      size_t total = HOST_HEADER_LEN + payload_len + HOST_CRC_LEN;
      if (length_ < total) return false;
      uint16_t expected = (uint16_t)buffer_[HOST_HEADER_LEN + payload_len] |
                          ((uint16_t)buffer_[HOST_HEADER_LEN + payload_len + 1] << 8);
      if (crc16_ccitt(buffer_ + 2, HOST_HEADER_LEN - 2 + payload_len) != expected) {
        memmove(buffer_, buffer_ + 1, length_ - 1);
        length_--;
        continue;
      }
      out.type = buffer_[3];
      out.flags = buffer_[4];
      out.seq = (uint16_t)buffer_[5] | ((uint16_t)buffer_[6] << 8);
      out.len = payload_len;
      memcpy(out.payload, buffer_ + HOST_HEADER_LEN, payload_len);
      memmove(buffer_, buffer_ + total, length_ - total);
      length_ -= total;
      return true;
    }
    return false;
  }

 private:
  uint8_t buffer_[1400];
  size_t length_ = 0;
};

class HostLink {
 public:
  void begin() {
    parserUsb_.reset();
    parserUart_.reset();
  }

  void poll() {
    uint8_t chunk[512];
    if (Serial.available()) {
      size_t n = Serial.readBytes(chunk, min((size_t)Serial.available(), sizeof(chunk)));
      if (n) parserUsb_.feed(chunk, n);
    }
    if (Serial0.available()) {
      size_t n = Serial0.readBytes(chunk, min((size_t)Serial0.available(), sizeof(chunk)));
      if (n) parserUart_.feed(chunk, n);
    }
    HostFrame frame;
    while (parserUsb_.next(frame)) {
      active_ = PORT_USB;
      dispatch(*this, PORT_USB, frame);
    }
    while (parserUart_.next(frame)) {
      active_ = PORT_UART;
      dispatch(*this, PORT_UART, frame);
    }
  }

  void send(uint8_t type, const uint8_t *payload, uint16_t len) {
    if (len > HOST_MAX_PAYLOAD) return;
    uint8_t frame[HOST_MAX_FRAME];
    frame[0] = HOST_MAGIC_0;
    frame[1] = HOST_MAGIC_1;
    frame[2] = HOST_VERSION;
    frame[3] = type;
    frame[4] = 0;
    frame[5] = (uint8_t)(hostSeq_ & 0xFF);
    frame[6] = (uint8_t)(hostSeq_ >> 8);
    frame[7] = (uint8_t)(len & 0xFF);
    frame[8] = (uint8_t)(len >> 8);
    if (len) memcpy(frame + HOST_HEADER_LEN, payload, len);
    uint16_t crc = crc16_ccitt(frame + 2, HOST_HEADER_LEN - 2 + len);
    frame[HOST_HEADER_LEN + len] = (uint8_t)(crc & 0xFF);
    frame[HOST_HEADER_LEN + len + 1] = (uint8_t)(crc >> 8);
    hostSeq_++;
    Stream *out = nullptr;
    if (active_ == PORT_USB && Serial) out = &Serial;
    else out = &Serial0;
    if (out) out->write(frame, HOST_HEADER_LEN + len + HOST_CRC_LEN);
  }

  void sendJson(uint8_t type, const char *json) {
    send(type, (const uint8_t *)json, (uint16_t)strlen(json));
  }

  void sendError(const char *message) {
    char escaped[180];
    char body[256];
    json_escape(message, escaped, sizeof(escaped));
    snprintf(body, sizeof(body), "{\"message\":\"%s\"}", escaped);
    sendJson(HOST_ERROR, body);
  }

  HostPort active() const { return active_; }

 private:
  static void dispatch(HostLink &link, HostPort port, const HostFrame &frame);
  HostParser parserUsb_;
  HostParser parserUart_;
  HostPort active_ = PORT_UART;
  uint16_t hostSeq_ = 0;
};

static HostLink hostLink;

// ---------------------------------------------------------------------------
// ESP-NOW state
// ---------------------------------------------------------------------------

static uint8_t broadcastMac[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
static uint8_t peerMac[6] = {0};
static bool peerValid = false;
static bool paired = false;
static bool peerOnline = false;
static uint32_t lastPeerSeen = 0;
static int8_t peerRssi = 0;
static char peerName[33] = "";

static const uint8_t TX_QUEUE_SIZE = 192;
struct TxPacket {
  uint16_t len;
  uint8_t data[RADIO_PACKET_MAX];
};
static TxPacket txQueue[TX_QUEUE_SIZE];
static uint8_t txHead = 0;
static uint8_t txTail = 0;
static uint8_t txCount = 0;
static uint32_t lastRadioSend = 0;
static uint32_t lastDiscovery = 0;
static uint32_t lastQueueWarn = 0;
static uint32_t rxDropped = 0;
static uint16_t nextMsgId = 0;

static QueueHandle_t peerQueue = nullptr;
struct PeerPacket {
  uint16_t len;
  uint8_t data[HOST_MAX_PAYLOAD];
};

static const uint8_t REASSEMBLY_SLOTS = 4;
struct ReassemblySlot {
  bool active = false;
  uint32_t session = 0;
  uint16_t msgId = 0;
  uint16_t count = 0;
  uint16_t total = 0;
  uint32_t crc = 0;
  uint32_t updated = 0;
  uint8_t mask = 0;
  uint8_t got = 0;
  uint8_t data[HOST_MAX_PAYLOAD];
};
static ReassemblySlot reassemblySlots[REASSEMBLY_SLOTS];

// ---------------------------------------------------------------------------
// Forward declarations
// ---------------------------------------------------------------------------

static void dispatch_host_frame(HostLink &link, HostPort port, const HostFrame &frame);

void HostLink::dispatch(HostLink &link, HostPort port, const HostFrame &frame) {
  (void)port;
  dispatch_host_frame(link, port, frame);
}

static void radio_send_discovery();
static void radio_clear_peer(bool erase);
static void radio_apply_config(const char *code, long newChannel);
static bool radio_install_broadcast();
static void save_peer();
static void status_json(char *out, size_t outLen, bool includeType);

// ---------------------------------------------------------------------------
// Peer management
// ---------------------------------------------------------------------------

static bool add_peer(const uint8_t mac[6]) {
  if (!radioReady) return false;
  esp_now_peer_info_t info = {};
  memcpy(info.peer_addr, mac, 6);
  info.channel = channel;
  info.ifidx = WIFI_IF_STA;
  info.encrypt = true;
  memcpy(info.lmk, lmk, 16);
  esp_now_del_peer(mac);  // ignore not-found
  esp_err_t err = esp_now_add_peer(&info);
  if (err != ESP_OK) {
    return false;
  }
  memcpy(peerMac, mac, 6);
  peerValid = true;
  paired = true;
  return true;
}

static bool radio_install_broadcast() {
  if (!radioReady) return false;
  esp_now_del_peer(broadcastMac);  // ignore not-found
  esp_now_peer_info_t broadcast = {};
  memcpy(broadcast.peer_addr, broadcastMac, 6);
  broadcast.channel = channel;
  broadcast.ifidx = WIFI_IF_STA;
  broadcast.encrypt = false;
  return esp_now_add_peer(&broadcast) == ESP_OK;
}

static void save_peer() {
  if (peerValid) {
    prefs.putBytes("peer", peerMac, 6);
    prefs.putBool("paired", true);
    prefs.putUInt("peer_hash", pairHash);
  } else {
    prefs.remove("peer");
    prefs.putBool("paired", false);
  }
}

static void radio_clear_peer(bool erase) {
  if (peerValid) esp_now_del_peer(peerMac);
  peerValid = false;
  paired = false;
  peerOnline = false;
  peerName[0] = '\0';
  txHead = txTail = txCount = 0;
  for (uint8_t i = 0; i < REASSEMBLY_SLOTS; i++) reassemblySlots[i].active = false;
  if (erase) save_peer();
}

static void peer_seen(const uint8_t mac[6], const char *name, int rssi) {
  if (memcmp(mac, ownMac, 6) == 0) return;
  bool changed = !peerValid || memcmp(peerMac, mac, 6) != 0;
  if (changed) {
    if (!add_peer(mac)) {
      return;
    }
    save_peer();
  }
  if (name && name[0]) {
    strncpy(peerName, name, sizeof(peerName) - 1);
    peerName[sizeof(peerName) - 1] = '\0';
  }
  lastPeerSeen = millis();
  peerOnline = true;
  peerRssi = (int8_t)rssi;
}

// ---------------------------------------------------------------------------
// Radio TX
// ---------------------------------------------------------------------------

static bool tx_push(const uint8_t *data, uint16_t len) {
  if (len > RADIO_PACKET_MAX || txCount >= TX_QUEUE_SIZE) return false;
  TxPacket &slot = txQueue[txTail];
  slot.len = len;
  memcpy(slot.data, data, len);
  txTail = (txTail + 1) % TX_QUEUE_SIZE;
  txCount++;
  return true;
}

static bool tx_pop() {
  if (!txCount) return false;
  txHead = (txHead + 1) % TX_QUEUE_SIZE;
  txCount--;
  return true;
}

static void radio_enqueue_app(const uint8_t *payload, uint16_t len) {
  if (!peerValid) {
    uint32_t now = millis();
    if (now - lastQueueWarn > 1500) {
      lastQueueWarn = now;
      hostLink.sendError("对端尚未配对，数据未发送");
    }
    return;
  }
  if (len > HOST_MAX_PAYLOAD) return;
  uint16_t count = (len + RADIO_MAX_PAYLOAD - 1) / RADIO_MAX_PAYLOAD;
  if (count == 0) count = 1;
  if (count > RADIO_MAX_FRAGS) return;
  if (txCount + count > TX_QUEUE_SIZE) {
    rxDropped++;
    uint32_t now = millis();
    if (now - lastQueueWarn > 1500) {
      lastQueueWarn = now;
      hostLink.sendError("无线发送队列已满，文件分片会在应用层重传");
    }
    return;
  }
  uint32_t crc = crc32_buf(payload, len);
  uint16_t msgId = nextMsgId++;
  for (uint16_t i = 0; i < count; i++) {
    uint16_t offset = (uint32_t)i * RADIO_MAX_PAYLOAD;
    uint16_t fragLen = min((uint16_t)RADIO_MAX_PAYLOAD, (uint16_t)(len - offset));
    RadioHeader h = {};
    h.magic = RADIO_MAGIC;
    h.version = RADIO_VERSION;
    h.type = RADIO_DATA;
    h.pair_hash = pairHash;
    h.session = sessionId;
    h.msg_id = msgId;
    h.frag_index = i;
    h.frag_count = count;
    h.frag_len = fragLen;
    h.total_len = len;
    h.crc32 = crc;
    uint8_t packet[RADIO_PACKET_MAX];
    memcpy(packet, &h, RADIO_HEADER_LEN);
    memcpy(packet + RADIO_HEADER_LEN, payload + offset, fragLen);
    if (!tx_push(packet, RADIO_HEADER_LEN + fragLen)) {
      rxDropped++;
      return;
    }
  }
}

static void radio_pump_tx() {
  if (!radioReady || !peerValid || !txCount) return;
  // ESP-NOW is asynchronous: calling esp_now_send() every 2 ms can outrun
  // the radio TX queue and silently lose the 2nd/3rd fragment of a file
  // chunk or LLM request.  A small gap makes multi-fragment messages
  // reliable at the cost of a little throughput.
  if (millis() - lastRadioSend < 6) return;
  lastRadioSend = millis();
  TxPacket &packet = txQueue[txHead];
  esp_err_t err = esp_now_send(peerMac, packet.data, packet.len);
  if (err == ESP_OK) {
    tx_pop();
  } else if (err == ESP_ERR_ESPNOW_NO_MEM) {
    lastRadioSend = millis() + 4;  // back off, keep the packet
  } else {
    tx_pop();
    rxDropped++;
  }
}

static void radio_send_discovery() {
  if (!radioReady || !pairHash) return;
  uint8_t packet[RADIO_HEADER_LEN + 33];
  RadioHeader h = {};
  h.magic = RADIO_MAGIC;
  h.version = RADIO_VERSION;
  h.type = RADIO_DISCOVER;
  h.pair_hash = pairHash;
  h.session = sessionId;
  memcpy(packet, &h, RADIO_HEADER_LEN);
  uint8_t nameLen = (uint8_t)strlen(nickname);
  if (nameLen > 32) nameLen = 32;
  memcpy(packet + RADIO_HEADER_LEN, nickname, nameLen);
  esp_now_send(broadcastMac, packet, RADIO_HEADER_LEN + nameLen);
}

// ---------------------------------------------------------------------------
// Radio RX / reassembly
// ---------------------------------------------------------------------------

static void handle_radio_data(const uint8_t *src, const RadioHeader &h, const uint8_t *data, uint16_t len) {
  if (h.frag_count == 0 || h.frag_count > RADIO_MAX_FRAGS) return;
  if (h.total_len > HOST_MAX_PAYLOAD || h.frag_index >= h.frag_count) return;
  if (h.frag_len > RADIO_MAX_PAYLOAD || len < h.frag_len) return;
  uint16_t offset = (uint32_t)h.frag_index * RADIO_MAX_PAYLOAD;
  if (offset + h.frag_len > h.total_len) return;

  // Several messages can be in flight at once (file chunk, LLM request,
  // presence heartbeat).  A single reassembly buffer gets reset when the
  // next message arrives, which silently drops every multi-fragment frame.
  ReassemblySlot *slot = nullptr;
  for (uint8_t i = 0; i < REASSEMBLY_SLOTS; i++) {
    ReassemblySlot &candidate = reassemblySlots[i];
    if (candidate.active && millis() - candidate.updated > 10000) {
      candidate.active = false;  // never let a lost fragment occupy a slot forever
    }
    if (candidate.active && candidate.session == h.session &&
        candidate.msgId == h.msg_id && candidate.total == h.total_len) {
      slot = &candidate;
      break;
    }
  }
  if (!slot) {
    for (uint8_t i = 0; i < REASSEMBLY_SLOTS; i++) {
      if (!reassemblySlots[i].active) {
        slot = &reassemblySlots[i];
        break;
      }
    }
  }
  if (!slot) {
    rxDropped++;
    return;
  }
  if (!slot->active) {
    slot->active = true;
    slot->session = h.session;
    slot->msgId = h.msg_id;
    slot->count = h.frag_count;
    slot->total = h.total_len;
    slot->crc = h.crc32;
    slot->updated = millis();
    slot->mask = 0;
    slot->got = 0;
  }
  slot->updated = millis();
  uint8_t bit = (uint8_t)(1u << h.frag_index);
  if (slot->mask & bit) return;  // duplicate fragment
  memcpy(slot->data + offset, data, h.frag_len);
  slot->mask |= bit;
  slot->got++;
  if (slot->got < slot->count) return;

  slot->active = false;
  if (crc32_buf(slot->data, slot->total) != slot->crc) {
    rxDropped++;
    return;
  }
  if (peerQueue) {
    PeerPacket packet;
    packet.len = slot->total;
    memcpy(packet.data, slot->data, slot->total);
    if (xQueueSend(peerQueue, &packet, 0) != pdTRUE) {
      rxDropped++;
    }
  }
}

static void on_radio_recv(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  if (info == nullptr || info->src_addr == nullptr) return;
  const uint8_t *mac = info->src_addr;
  if (len < RADIO_HEADER_LEN) return;
  RadioHeader h;
  memcpy(&h, data, RADIO_HEADER_LEN);
  if (h.magic != RADIO_MAGIC || h.version != RADIO_VERSION) return;
  if (h.pair_hash != pairHash) return;

  if (h.type == RADIO_DISCOVER) {
    char name[33];
    uint16_t nameLen = (uint16_t)len - RADIO_HEADER_LEN;
    if (nameLen > 32) nameLen = 32;
    memcpy(name, data + RADIO_HEADER_LEN, nameLen);
    name[nameLen] = '\0';
    peer_seen(mac, name, 0);
    return;
  }
  if (h.type != RADIO_DATA) return;

  peer_seen(mac, nullptr, 0);
  handle_radio_data(mac, h, data + RADIO_HEADER_LEN, (uint16_t)len - RADIO_HEADER_LEN);
}

// ---------------------------------------------------------------------------
// Host frame dispatch
// ---------------------------------------------------------------------------

static const char *bool_json(bool value) { return value ? "true" : "false"; }

static void status_json(char *out, size_t outLen, bool includeType) {
  char mac[18];
  char peer[18] = "";
  char escapedCode[80];
  char escapedName[80];
  char escapedPeerName[80];
  mac_to_str(ownMac, mac);
  if (peerValid) mac_to_str(peerMac, peer);
  json_escape(pairCode, escapedCode, sizeof(escapedCode));
  json_escape(nickname, escapedName, sizeof(escapedName));
  json_escape(peerName, escapedPeerName, sizeof(escapedPeerName));
  bool online = peerValid && (millis() - lastPeerSeen < 6000);
  snprintf(out, outLen,
           "%s\"paired\":%s,\"online\":%s,\"peer\":\"%s\",\"peer_name\":\"%s\","
           "\"rssi\":%d,\"channel\":%u,\"pair_code\":\"%s\",\"nickname\":\"%s\","
           "\"fw\":\"%s\",\"proto\":1,\"uptime\":%lu,\"txq\":%u,\"rx_drop\":%lu",
           includeType ? "\"type\":\"status\"," : "",
           bool_json(paired || peerValid), bool_json(online), peer, escapedPeerName,
           peerRssi, channel, escapedCode, escapedName,
           FW_VERSION, (unsigned long)millis(), txCount, (unsigned long)rxDropped);
}

static void send_status_event() {
  char body[640];
  status_json(body, sizeof(body), true);
  hostLink.sendJson(HOST_EVENT, body);
}

static void send_hello_ack() {
  char mac[18];
  char peer[18] = "";
  char body[640];
  mac_to_str(ownMac, mac);
  if (peerValid) mac_to_str(peerMac, peer);
  snprintf(body, sizeof(body),
           "{\"device\":\"WarmLink\",\"fw\":\"%s\",\"proto\":1,\"chip\":\"ESP32-S3\","
           "\"mac\":\"%s\",\"pair_code\":\"%s\",\"channel\":%u,\"paired\":%s,"
           "\"online\":%s,\"peer\":\"%s\",\"features\":[\"uart\",\"usb\",\"espnow\"]}",
           FW_VERSION, mac, pairCode, channel, bool_json(paired || peerValid),
           bool_json(peerValid && (millis() - lastPeerSeen < 6000)), peer);
  hostLink.sendJson(HOST_HELLO_ACK, body);
}

static void send_config_ack() {
  char body[640];
  status_json(body, sizeof(body), false);
  char wrapped[700];
  snprintf(wrapped, sizeof(wrapped), "{\"type\":\"config_ack\",%s}", body);
  hostLink.sendJson(HOST_CONFIG_ACK, wrapped);
}

static void send_control_ack(const char *cmd) {
  char body[160];
  snprintf(body, sizeof(body), "{\"cmd\":\"%s\",\"ok\":true,\"paired\":false}", cmd);
  hostLink.sendJson(HOST_CONTROL_ACK, body);
}

static void dispatch_host_frame(HostLink &link, HostPort port, const HostFrame &frame) {
  (void)port;
  switch (frame.type) {
    case HOST_HELLO: {
      char code[33];
      long ch = 0;
      if (json_get_string((const char *)frame.payload, "pair_code", code, sizeof(code))) {
        // The explicit CONFIG frame is authoritative; the hello fields are a
        // convenient fallback for tools that only implement the handshake.
      }
      if (json_get_long((const char *)frame.payload, "channel", &ch)) {
        // ignored until CONFIG, so a half-configured UI cannot move the radio
      }
      send_hello_ack();
      send_status_event();
      break;
    }
    case HOST_CONFIG: {
      char code[33];
      char nick[33];
      long ch = 0;
      const char *json = (const char *)frame.payload;
      if (json_get_string(json, "pair_code", code, sizeof(code))) {
        normalize_pair_code(code, code);
      } else {
        strncpy(code, pairCode, sizeof(code) - 1);
        code[sizeof(code) - 1] = '\0';
      }
      if (json_get_string(json, "nickname", nick, sizeof(nick)) && nick[0]) {
        strncpy(nickname, nick, sizeof(nickname) - 1);
        nickname[sizeof(nickname) - 1] = '\0';
      }
      if (!json_get_long(json, "channel", &ch)) ch = channel;
      radio_apply_config(code, ch);
      send_config_ack();
      send_status_event();
      break;
    }
    case HOST_DATA: {
      radio_enqueue_app(frame.payload, frame.len);
      break;
    }
    case HOST_CONTROL: {
      char cmd[24] = "";
      json_get_string((const char *)frame.payload, "cmd", cmd, sizeof(cmd));
      if (!strcmp(cmd, "pair_clear")) {
        radio_clear_peer(true);
        radio_send_discovery();
        send_control_ack("pair_clear");
        send_status_event();
      } else if (!strcmp(cmd, "status")) {
        send_status_event();
      } else if (!strcmp(cmd, "reboot")) {
        send_control_ack("reboot");
        delay(120);
        ESP.restart();
      } else {
        send_control_ack(cmd);
      }
      break;
    }
    case HOST_PING: {
      long stamp = 0;
      json_get_long((const char *)frame.payload, "t", &stamp);
      char body[80];
      snprintf(body, sizeof(body), "{\"t\":%ld}", stamp);
      link.sendJson(HOST_PONG, body);
      break;
    }
    case HOST_PONG:
      break;
    default:
      break;
  }
}

// ---------------------------------------------------------------------------
// Pairing / configuration
// ---------------------------------------------------------------------------

static void radio_apply_config(const char *code, long newChannel) {
  if (newChannel < 1 || newChannel > 13) newChannel = DEFAULT_CHANNEL;
  bool codeChanged = strcmp(code, pairCode) != 0;
  bool channelChanged = (uint8_t)newChannel != channel;
  strncpy(pairCode, code, sizeof(pairCode) - 1);
  pairCode[sizeof(pairCode) - 1] = '\0';
  channel = (uint8_t)newChannel;
  pairHash = fnv1a_upper(pairCode);
  derive_lmk(pairCode, lmk);
  if (codeChanged || channelChanged) {
    radio_clear_peer(true);
    paired = false;
    if (radioReady) {
      esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
      // ESP-NOW keeps the broadcast peer's old channel; refresh it after a hop.
      radio_install_broadcast();
    }
  }
  save_config();
  save_peer();
}

// ---------------------------------------------------------------------------
// LED
// ---------------------------------------------------------------------------

static uint32_t lastLed = 0;
static void update_led() {
#ifdef RGB_BUILTIN
  if (millis() - lastLed < 40) return;
  lastLed = millis();
  bool online = peerValid && (millis() - lastPeerSeen < 6000);
  uint8_t r = 0, g = 0, b = 0;
  if (online) {
    r = 0; g = 18; b = 22;
  } else if (txCount || rxDropped) {
    r = 24; g = 10; b = 0;
  } else {
    uint8_t pulse = (uint8_t)((sinf(millis() / 420.0f) + 1.0f) * 8.0f);
    r = 10 + pulse / 2; g = 4 + pulse / 4; b = 0;
  }
  rgbLedWrite(RGB_BUILTIN, r, g, b);
#endif
}

// ---------------------------------------------------------------------------
// Setup / loop
// ---------------------------------------------------------------------------

void setup() {
  // Frames larger than the 256-byte default UART/USB RX ring would be
  // truncated before the host parser sees them (files, LLM prompts).
  Serial.setRxBufferSize(16384);
  Serial0.setRxBufferSize(16384);
  Serial.begin(921600);
  Serial0.begin(921600, SERIAL_8N1, 44, 43);  // RX=GPIO44, TX=GPIO43 (UART0)
  Serial0.setTimeout(0);
  delay(120);

  // Bring the host link up before radio init. If Wi-Fi/ESP-NOW fails we can
  // still report the error to WarmLink instead of silently disappearing.
  hostLink.begin();
  Serial0.print("[WarmLink] boot fw=");
  Serial0.println(FW_VERSION);

  prefs.begin("warmlink", false);
  load_config();
  sessionId = esp_random();

  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  delay(150);
  WiFi.disconnect();
  delay(100);
  esp_wifi_set_ps(WIFI_PS_NONE);
  esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
  WiFi.macAddress(ownMac);

  peerQueue = xQueueCreate(6, sizeof(PeerPacket));

  esp_err_t nowErr = esp_now_init();
  if (nowErr != ESP_OK) {
    char msg[96];
    snprintf(msg, sizeof(msg), "ESP-NOW 初始化失败 (0x%X)", (unsigned)nowErr);
    hostLink.sendError(msg);
    Serial0.printf("[WarmLink] %s\n", msg);
  } else {
    esp_now_register_recv_cb(on_radio_recv);
    radioReady = true;
    radio_install_broadcast();
  }

  // Restore a known peer so the UI can show "paired/offline" after a reboot.
  size_t stored = prefs.getBytesLength("peer");
  if (radioReady && stored == 6 && prefs.getUInt("peer_hash", 0) == pairHash) {
    uint8_t saved[6];
    prefs.getBytes("peer", saved, 6);
    if (add_peer(saved)) {
      paired = true;
      peerValid = true;
      peerOnline = false;
      save_peer();
    }
  }

  radio_send_discovery();
  lastDiscovery = millis();
}

void loop() {
  hostLink.poll();

  while (peerQueue) {
    PeerPacket packet;
    if (xQueueReceive(peerQueue, &packet, 0) != pdTRUE) break;
    hostLink.send(HOST_PEER_DATA, packet.data, packet.len);
  }

  radio_pump_tx();

  if (millis() - lastDiscovery >= 1500) {
    lastDiscovery = millis();
    radio_send_discovery();
  }

  if (peerValid && peerOnline && millis() - lastPeerSeen > 6000) {
    peerOnline = false;
    txHead = txTail = txCount = 0;
    send_status_event();
  }

  static uint32_t lastStatus = 0;
  if (millis() - lastStatus >= 2000) {
    lastStatus = millis();
    send_status_event();
  }

  update_led();
  delay(1);
}
