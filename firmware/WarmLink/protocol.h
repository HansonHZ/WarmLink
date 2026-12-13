/*
 * WarmLink ESP32-S3 firmware — wire constants.
 *
 * Keep every value in this file in sync with warmlink/core/protocol.py.
 * Host frame: A5 5A | ver | type | flags | seq(le16) | len(le16) | payload | crc16(le16)
 * The CRC covers ver..payload (not the magic), CCITT-FALSE, init 0xFFFF.
 */
#pragma once

#include <Arduino.h>

static const uint8_t HOST_MAGIC_0 = 0xA5;
static const uint8_t HOST_MAGIC_1 = 0x5A;
static const uint8_t HOST_VERSION = 1;
static const uint16_t HOST_MAX_PAYLOAD = 1024;
static const uint16_t HOST_HEADER_LEN = 9;
static const uint16_t HOST_CRC_LEN = 2;
static const uint16_t HOST_MAX_FRAME = HOST_HEADER_LEN + HOST_MAX_PAYLOAD + HOST_CRC_LEN;

enum HostFrameType : uint8_t {
  HOST_HELLO = 0x01,
  HOST_HELLO_ACK = 0x02,
  HOST_CONFIG = 0x03,
  HOST_CONFIG_ACK = 0x04,
  HOST_DATA = 0x10,
  HOST_PEER_DATA = 0x11,
  HOST_CONTROL = 0x20,
  HOST_CONTROL_ACK = 0x21,
  HOST_PING = 0x30,
  HOST_PONG = 0x31,
  HOST_EVENT = 0x40,
  HOST_ERROR = 0x41,
};

// ESP-NOW carries at most 250 bytes.  Keep a fixed 26-byte radio header and
// 220 bytes of application payload per fragment (246 bytes on the air).
static const uint16_t RADIO_MAGIC = 0x574C;  // 'W','L' little endian
static const uint8_t RADIO_VERSION = 1;
static const uint16_t RADIO_MAX_PAYLOAD = 220;
static const uint8_t RADIO_MAX_FRAGS = 8;    // 8 * 220 >= 1024
static const uint16_t RADIO_HEADER_LEN = 26;
static const uint16_t RADIO_PACKET_MAX = RADIO_HEADER_LEN + RADIO_MAX_PAYLOAD;

enum RadioType : uint8_t {
  RADIO_DISCOVER = 1,
  RADIO_DATA = 2,
};

struct __attribute__((packed)) RadioHeader {
  uint16_t magic;
  uint8_t version;
  uint8_t type;
  uint32_t pair_hash;
  uint32_t session;
  uint16_t msg_id;
  uint16_t frag_index;
  uint16_t frag_count;
  uint16_t frag_len;
  uint16_t total_len;
  uint32_t crc32;
};

static_assert(sizeof(RadioHeader) == RADIO_HEADER_LEN, "radio header layout changed");
