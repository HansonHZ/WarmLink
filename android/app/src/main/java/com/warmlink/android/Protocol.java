package com.warmlink.android;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * WarmLink host/app framing, byte-for-byte compatible with warmlink/core/protocol.py.
 * Little-endian throughout.
 */
final class Protocol {
    static final byte[] HOST_MAGIC = new byte[]{(byte) 0xA5, 0x5A};
    static final int HOST_VERSION = 1;
    static final int HOST_HEADER_LEN = 9;
    static final int HOST_MAX_PAYLOAD = 1024;

    static final int HOST_HELLO = 0x01;
    static final int HOST_HELLO_ACK = 0x02;
    static final int HOST_DATA = 0x10;
    static final int HOST_PEER_DATA = 0x11;
    static final int HOST_EVENT = 0x40;
    static final int HOST_ERROR = 0x41;

    static final byte[] APP_MAGIC = new byte[]{'W', 'L'};
    static final int APP_VERSION = 1;
    static final int APP_HEADER_LEN = 15;

    static final int APP_CHAT = 1;
    static final int APP_LLM_REQ = 8;
    static final int APP_LLM_START = 9;
    static final int APP_LLM_DELTA = 10;
    static final int APP_LLM_DONE = 11;
    static final int APP_LLM_ERROR = 12;
    static final int APP_LLM_CANCEL = 13;
    static final int APP_PRESENCE = 17;

    private Protocol() {
    }

    static byte[] buildHostFrame(int type, byte[] payload, int seq, int flags) {
        int len = payload == null ? 0 : payload.length;
        if (len > HOST_MAX_PAYLOAD) {
            throw new IllegalArgumentException("payload too large: " + len);
        }
        ByteBuffer buffer = ByteBuffer.allocate(HOST_HEADER_LEN + len + 2).order(ByteOrder.LITTLE_ENDIAN);
        buffer.put(HOST_MAGIC);
        buffer.put((byte) HOST_VERSION);
        buffer.put((byte) type);
        buffer.put((byte) flags);
        buffer.putShort((short) seq);
        buffer.putShort((short) len);
        if (len > 0) {
            buffer.put(payload);
        }
        byte[] body = buffer.array();
        int crc = crc16(body, 2, HOST_HEADER_LEN + len - 2);
        buffer.putShort((short) crc);
        return buffer.array();
    }

    static byte[] buildAppFrame(int kind, int frameId, JSONObject json, byte[] data, int flags, int part, int parts) {
        byte[] jsonBytes = (json == null ? new JSONObject() : json).toString().getBytes(StandardCharsets.UTF_8);
        int dataLen = data == null ? 0 : data.length;
        int total = APP_HEADER_LEN + jsonBytes.length + dataLen;
        if (total > HOST_MAX_PAYLOAD) {
            throw new IllegalArgumentException("app frame too large: " + total);
        }
        ByteBuffer buffer = ByteBuffer.allocate(total).order(ByteOrder.LITTLE_ENDIAN);
        buffer.put(APP_MAGIC);
        buffer.put((byte) APP_VERSION);
        buffer.put((byte) kind);
        buffer.put((byte) flags);
        buffer.putInt(frameId);
        buffer.putShort((short) part);
        buffer.putShort((short) parts);
        buffer.putShort((short) jsonBytes.length);
        buffer.put(jsonBytes);
        if (dataLen > 0) {
            buffer.put(data);
        }
        return buffer.array();
    }

    static int crc16(byte[] data, int offset, int length) {
        int crc = 0xFFFF;
        for (int i = offset; i < offset + length; i++) {
            crc ^= (data[i] & 0xFF) << 8;
            for (int bit = 0; bit < 8; bit++) {
                if ((crc & 0x8000) != 0) {
                    crc = ((crc << 1) ^ 0x1021) & 0xFFFF;
                } else {
                    crc = (crc << 1) & 0xFFFF;
                }
            }
        }
        return crc;
    }

    static final class HostFrame {
        final int type;
        final int flags;
        final int seq;
        final byte[] payload;

        HostFrame(int type, int flags, int seq, byte[] payload) {
            this.type = type;
            this.flags = flags;
            this.seq = seq;
            this.payload = payload;
        }

        JSONObject json() {
            if (payload == null || payload.length == 0) {
                return new JSONObject();
            }
            try {
                return new JSONObject(new String(payload, StandardCharsets.UTF_8));
            } catch (JSONException ignored) {
                return new JSONObject();
            }
        }
    }

    static final class AppFrame {
        final int kind;
        final int flags;
        final int frameId;
        final int part;
        final int parts;
        final JSONObject json;
        final byte[] data;

        AppFrame(int kind, int flags, int frameId, int part, int parts, JSONObject json, byte[] data) {
            this.kind = kind;
            this.flags = flags;
            this.frameId = frameId;
            this.part = part;
            this.parts = parts;
            this.json = json;
            this.data = data;
        }
    }

    static AppFrame parseAppFrame(byte[] payload) throws JSONException {
        if (payload == null || payload.length < APP_HEADER_LEN) {
            throw new JSONException("short app frame");
        }
        ByteBuffer buffer = ByteBuffer.wrap(payload).order(ByteOrder.LITTLE_ENDIAN);
        byte[] magic = new byte[2];
        buffer.get(magic);
        int version = buffer.get() & 0xFF;
        int kind = buffer.get() & 0xFF;
        int flags = buffer.get() & 0xFF;
        int frameId = buffer.getInt();
        int part = buffer.getShort() & 0xFFFF;
        int parts = buffer.getShort() & 0xFFFF;
        int jsonLen = buffer.getShort() & 0xFFFF;
        if (magic[0] != APP_MAGIC[0] || magic[1] != APP_MAGIC[1] || version != APP_VERSION) {
            throw new JSONException("bad app magic/version");
        }
        if (APP_HEADER_LEN + jsonLen > payload.length) {
            throw new JSONException("bad json length");
        }
        byte[] jsonBytes = new byte[jsonLen];
        buffer.get(jsonBytes);
        byte[] data = new byte[payload.length - APP_HEADER_LEN - jsonLen];
        buffer.get(data);
        JSONObject json = jsonLen == 0 ? new JSONObject() : new JSONObject(new String(jsonBytes, StandardCharsets.UTF_8));
        return new AppFrame(kind, flags, frameId, part, parts, json, data);
    }

    /** Incremental host-frame parser; noise tolerant like the desktop parser. */
    static final class HostParser {
        private final ByteArrayOutputStream buffer = new ByteArrayOutputStream(8192);

        List<HostFrame> feed(byte[] chunk) {
            List<HostFrame> frames = new ArrayList<>();
            if (chunk != null && chunk.length > 0) {
                buffer.write(chunk, 0, chunk.length);
            }
            byte[] data = buffer.toByteArray();
            int index = 0;
            while (true) {
                int start = findMagic(data, index);
                if (start < 0) {
                    int keep = data.length > 0 ? 1 : 0;
                    index = data.length - keep;
                    break;
                }
                if (data.length - start < HOST_HEADER_LEN) {
                    index = start;
                    break;
                }
                int version = data[start + 2] & 0xFF;
                int type = data[start + 3] & 0xFF;
                int flags = data[start + 4] & 0xFF;
                int seq = (data[start + 5] & 0xFF) | ((data[start + 6] & 0xFF) << 8);
                int length = (data[start + 7] & 0xFF) | ((data[start + 8] & 0xFF) << 8);
                if (version != HOST_VERSION || length > HOST_MAX_PAYLOAD) {
                    index = start + 1;
                    continue;
                }
                int frameLen = HOST_HEADER_LEN + length + 2;
                if (data.length - start < frameLen) {
                    index = start;
                    break;
                }
                int expected = (data[start + HOST_HEADER_LEN + length] & 0xFF)
                        | ((data[start + HOST_HEADER_LEN + length + 1] & 0xFF) << 8);
                int actual = crc16(data, start + 2, HOST_HEADER_LEN + length - 2);
                if (expected != actual) {
                    index = start + 1;
                    continue;
                }
                byte[] payload = new byte[length];
                System.arraycopy(data, start + HOST_HEADER_LEN, payload, 0, length);
                frames.add(new HostFrame(type, flags, seq, payload));
                index = start + frameLen;
            }
            byte[] rest = new byte[Math.max(0, data.length - index)];
            if (rest.length > 0) {
                System.arraycopy(data, index, rest, 0, rest.length);
            }
            buffer.reset();
            buffer.write(rest, 0, rest.length);
            return frames;
        }

        private int findMagic(byte[] data, int from) {
            for (int i = from; i + 1 < data.length; i++) {
                if (data[i] == HOST_MAGIC[0] && data[i + 1] == HOST_MAGIC[1]) {
                    return i;
                }
            }
            return -1;
        }
    }
}
