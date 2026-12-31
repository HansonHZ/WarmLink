package com.warmlink.android;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.text.method.ScrollingMovementMethod;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.util.List;

/**
 * WarmLink Android MVP.
 *
 * USB host CDC-ACM -> ESP32-S3 native USB -> ESP-NOW -> PC.
 * Supports chat and remote LLM requests. File/terminal transfer is intentionally
 * left for the next iteration.
 */
public class MainActivity extends Activity implements UsbCdcLink.Listener {
    private static final String ACTION_USB_PERMISSION = "com.warmlink.android.USB_PERMISSION";
    private static final int BG = Color.rgb(251, 246, 240);
    private static final int CARD = Color.WHITE;
    private static final int INK = Color.rgb(60, 48, 39);
    private static final int MUTED = Color.rgb(139, 122, 108);
    private static final int CORAL = Color.rgb(242, 107, 87);
    private static final int GREEN = Color.rgb(63, 154, 139);

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Protocol.HostParser parser = new Protocol.HostParser();
    private final StringBuilder aiBuffer = new StringBuilder();

    private TextView statusView;
    private TextView logView;
    private ScrollView logScroll;
    private EditText input;
    private EditText pairEdit;
    private EditText channelEdit;
    private Button connectButton;
    private Button modeButton;
    private Button sendButton;

    private UsbManager usbManager;
    private UsbCdcLink link;
    private UsbDevice pendingDevice;
    private boolean aiMode;
    private boolean helloAck;
    private int hostSeq;
    private int frameId = 1000;
    private BroadcastReceiver usbReceiver;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        usbManager = (UsbManager) getSystemService(Context.USB_SERVICE);
        buildUi();
        registerUsbReceiver();
        handleUsbIntent(getIntent());
        appendLog("WarmLink Android 1.0.0");
        appendLog("用 USB-C 连接 ESP32-S3 的原生 USB 口，然后点「连接 USB」。");
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleUsbIntent(intent);
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(16), dp(14), dp(16), dp(12));
        root.setBackgroundColor(BG);

        TextView title = new TextView(this);
        title.setText("WarmLink 暖联");
        title.setTextColor(INK);
        title.setTextSize(24);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        root.addView(title);

        TextView subtitle = new TextView(this);
        subtitle.setText("USB-C · ESP32-S3 · 无线透传");
        subtitle.setTextColor(MUTED);
        subtitle.setTextSize(12);
        subtitle.setPadding(0, dp(2), 0, dp(10));
        root.addView(subtitle);

        LinearLayout statusCard = new LinearLayout(this);
        statusCard.setOrientation(LinearLayout.VERTICAL);
        statusCard.setPadding(dp(12), dp(9), dp(12), dp(9));
        statusCard.setBackgroundColor(CARD);
        statusView = new TextView(this);
        statusView.setText("未连接");
        statusView.setTextColor(MUTED);
        statusView.setTextSize(13);
        statusCard.addView(statusView);
        root.addView(statusCard, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setPadding(0, dp(8), 0, dp(4));

        connectButton = button("连接 USB", true);
        connectButton.setOnClickListener(v -> toggleConnection());
        actions.addView(connectButton, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        modeButton = button("模式：聊天", false);
        modeButton.setOnClickListener(v -> {
            aiMode = !aiMode;
            modeButton.setText(aiMode ? "模式：AI 模型" : "模式：聊天");
            input.setHint(aiMode ? "问模型一个问题…" : "输入聊天内容…");
        });
        LinearLayout.LayoutParams modeParams = new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        modeParams.setMargins(dp(8), 0, 0, 0);
        actions.addView(modeButton, modeParams);
        root.addView(actions);

        LinearLayout config = new LinearLayout(this);
        config.setOrientation(LinearLayout.HORIZONTAL);
        config.setPadding(0, dp(4), 0, dp(6));

        pairEdit = smallInput("配对码", "WARM-LINK");
        channelEdit = smallInput("信道", "6");
        channelEdit.setInputType(InputType.TYPE_CLASS_NUMBER);
        config.addView(pairEdit, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 2));
        LinearLayout.LayoutParams channelParams = new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        channelParams.setMargins(dp(8), 0, 0, 0);
        config.addView(channelEdit, channelParams);
        root.addView(config);

        logScroll = new ScrollView(this);
        logScroll.setBackgroundColor(CARD);
        logScroll.setPadding(dp(12), dp(10), dp(12), dp(10));
        logView = new TextView(this);
        logView.setTextColor(INK);
        logView.setTextSize(14);
        logView.setLineSpacing(dp(2), 1f);
        logView.setTextIsSelectable(true);
        logView.setMovementMethod(new ScrollingMovementMethod());
        logScroll.addView(logView);
        LinearLayout.LayoutParams logParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1);
        logParams.setMargins(0, dp(2), 0, dp(8));
        root.addView(logScroll, logParams);

        LinearLayout composer = new LinearLayout(this);
        composer.setOrientation(LinearLayout.HORIZONTAL);
        input = new EditText(this);
        input.setHint("输入聊天内容…");
        input.setTextSize(14);
        input.setSingleLine(false);
        input.setMaxLines(4);
        input.setPadding(dp(10), dp(6), dp(10), dp(6));
        input.setBackgroundColor(CARD);
        composer.addView(input, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        sendButton = button("发送", true);
        sendButton.setOnClickListener(v -> sendCurrent());
        LinearLayout.LayoutParams sendParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sendParams.setMargins(dp(8), 0, 0, 0);
        composer.addView(sendButton, sendParams);
        root.addView(composer);

        TextView footer = new TextView(this);
        footer.setText("聊天和模型请求经另一块 ESP32-S3 转发到电脑；不经过云端。");
        footer.setTextColor(MUTED);
        footer.setTextSize(10);
        footer.setPadding(0, dp(8), 0, 0);
        root.addView(footer);

        setContentView(root);
    }

    private Button button(String text, boolean primary) {
        Button button = new Button(this);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextSize(13);
        button.setTextColor(primary ? Color.WHITE : CORAL);
        button.setBackgroundColor(primary ? CORAL : CARD);
        button.setPadding(dp(10), dp(2), dp(10), dp(2));
        return button;
    }

    private EditText smallInput(String hint, String value) {
        EditText edit = new EditText(this);
        edit.setHint(hint);
        edit.setText(value);
        edit.setTextSize(13);
        edit.setSingleLine(true);
        edit.setPadding(dp(10), dp(4), dp(10), dp(4));
        edit.setBackgroundColor(CARD);
        return edit;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleUsbIntent(intent);
    }

    private void handleUsbIntent(Intent intent) {
        if (intent == null) {
            return;
        }
        if (UsbManager.ACTION_USB_DEVICE_ATTACHED.equals(intent.getAction())) {
            UsbDevice device = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
            if (device != null) {
                pendingDevice = device;
                requestPermission(device);
            }
        }
    }

    private void toggleConnection() {
        if (link != null && link.isOpen()) {
            link.close();
            link = null;
            helloAck = false;
            connectButton.setText("连接 USB");
            return;
        }
        connectUsb();
    }

    private void connectUsb() {
        if (usbManager == null) {
            appendLog("系统没有 USB Host 服务");
            return;
        }
        UsbDevice device = chooseDevice();
        if (device == null) {
            Toast.makeText(this, "没有发现 ESP32-S3 原生 USB CDC 设备", Toast.LENGTH_LONG).show();
            appendLog("未发现 CDC 设备。请用核心板标有 USB 的原生口，不要用 CH340 调试口。");
            return;
        }
        pendingDevice = device;
        if (!usbManager.hasPermission(device)) {
            requestPermission(device);
            return;
        }
        openDevice(device);
    }

    private UsbDevice chooseDevice() {
        if (pendingDevice != null && usbManager.hasPermission(pendingDevice)
                && UsbCdcLink.isCdcDevice(pendingDevice)) {
            return pendingDevice;
        }
        for (UsbDevice device : usbManager.getDeviceList().values()) {
            if (UsbCdcLink.isCdcDevice(device)) {
                return device;
            }
        }
        return null;
    }

    private void requestPermission(UsbDevice device) {
        if (usbManager == null || device == null) {
            return;
        }
        if (usbManager.hasPermission(device)) {
            openDevice(device);
            return;
        }
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            flags |= PendingIntent.FLAG_MUTABLE;
        }
        Intent intent = new Intent(ACTION_USB_PERMISSION).setPackage(getPackageName());
        PendingIntent pendingIntent = PendingIntent.getBroadcast(this, 0, intent, flags);
        appendLog("等待 USB 授权…");
        usbManager.requestPermission(device, pendingIntent);
    }

    private void openDevice(UsbDevice device) {
        if (link != null) {
            link.close();
        }
        helloAck = false;
        link = new UsbCdcLink(usbManager, device, this);
        if (link.open()) {
            connectButton.setText("断开 USB");
            sendHello();
            handler.postDelayed(this::sendHello, 900);
            handler.postDelayed(this::sendHello, 1800);
        }
    }

    private void sendHello() {
        if (link == null || !link.isOpen() || helloAck) {
            return;
        }
        int channel = 6;
        try {
            channel = Integer.parseInt(channelEdit.getText().toString().trim());
        } catch (NumberFormatException ignored) {
            // keep 6
        }
        try {
            JSONObject json = new JSONObject();
            json.put("app", "WarmLink");
            json.put("app_version", "1.0.0-android");
            json.put("proto", 1);
            json.put("nickname", "Android");
            json.put("pair_code", pairEdit.getText().toString().trim());
            json.put("channel", channel);
            json.put("mode", "usb");
            sendHost(Protocol.HOST_HELLO, json.toString().getBytes(StandardCharsets.UTF_8));
        } catch (JSONException ignored) {
            // strings cannot fail here
        }
    }

    private void sendPresence() {
        try {
            JSONObject json = new JSONObject();
            json.put("nickname", "Android");
            json.put("mode", "usb");
            json.put("app_version", "1.0.0-android");
            json.put("llm_role", "client");
            json.put("llm_model", "");
            json.put("ts", System.currentTimeMillis() / 1000L);
            sendApp(Protocol.APP_PRESENCE, json, null);
        } catch (JSONException ignored) {
        }
    }

    private void sendCurrent() {
        String text = input.getText().toString().trim();
        if (text.isEmpty()) {
            return;
        }
        if (link == null || !link.isOpen()) {
            Toast.makeText(this, "请先连接 USB", Toast.LENGTH_SHORT).show();
            return;
        }
        input.setText("");
        if (aiMode) {
            sendLlm(text);
        } else {
            sendChat(text);
        }
    }

    private void sendChat(String text) {
        try {
            JSONObject json = new JSONObject();
            json.put("text", text);
            json.put("nickname", "Android");
            json.put("ts", System.currentTimeMillis());
            sendApp(Protocol.APP_CHAT, json, null);
            appendLog("我：" + text);
        } catch (JSONException ignored) {
        }
    }

    private void sendLlm(String text) {
        try {
            JSONArray messages = new JSONArray();
            JSONObject message = new JSONObject();
            message.put("role", "user");
            message.put("content", text);
            messages.put(message);

            JSONObject json = new JSONObject();
            json.put("messages", messages);
            json.put("model", "");
            json.put("temperature", 0.7);
            json.put("max_tokens", 0);
            json.put("stream", true);
            int requestId = nextFrameId();
            aiBuffer.setLength(0);
            sendApp(Protocol.APP_LLM_REQ, json, null, requestId);
            appendLog("我：" + text);
        } catch (JSONException ignored) {
        }
    }

    private void sendApp(int kind, JSONObject json, byte[] data) {
        sendApp(kind, json, data, nextFrameId());
    }

    private void sendApp(int kind, JSONObject json, byte[] data, int requestId) {
        byte[] payload = Protocol.buildAppFrame(kind, requestId, json, data, 0, 0, 1);
        sendHost(Protocol.HOST_DATA, payload);
    }

    private void sendHost(int type, byte[] payload) {
        if (link == null || !link.isOpen()) {
            return;
        }
        hostSeq = (hostSeq + 1) & 0xFFFF;
        byte[] frame = Protocol.buildHostFrame(type, payload, hostSeq, 0);
        if (!link.write(frame)) {
            appendLog("发送失败，USB 连接可能已断开");
        }
    }

    private int nextFrameId() {
        frameId = (frameId + 1) & 0x7FFFFFFF;
        if (frameId == 0) {
            frameId = 1;
        }
        return frameId;
    }

    @Override
    public void onStatus(String message, boolean connected) {
        runOnUiThread(() -> {
            statusView.setText(message);
            statusView.setTextColor(connected ? GREEN : MUTED);
            if (!connected) {
                connectButton.setText("连接 USB");
            }
        });
    }

    @Override
    public void onBytes(byte[] data) {
        List<Protocol.HostFrame> frames = parser.feed(data);
        for (Protocol.HostFrame frame : frames) {
            handleHost(frame);
        }
    }

    private void handleHost(Protocol.HostFrame frame) {
        if (frame.type == Protocol.HOST_HELLO_ACK) {
            helloAck = true;
            JSONObject info = frame.json();
            String device = info.optString("device", "WarmLink");
            String firmware = info.optString("fw", "");
            String chip = info.optString("chip", "");
            runOnUiThread(() -> {
                statusView.setText("已连接 · " + device + (firmware.isEmpty() ? "" : " · fw " + firmware)
                        + (chip.isEmpty() ? "" : " · " + chip));
                statusView.setTextColor(GREEN);
            });
            sendPresence();
            return;
        }
        if (frame.type == Protocol.HOST_PEER_DATA) {
            try {
                handleApp(Protocol.parseAppFrame(frame.payload));
            } catch (JSONException exc) {
                appendLog("收到无法解析的应用帧");
            }
            return;
        }
        if (frame.type == Protocol.HOST_EVENT) {
            JSONObject event = frame.json();
            String name = event.optString("event", "");
            if (!name.isEmpty()) {
                appendLog("设备事件：" + event.toString());
            }
            return;
        }
        if (frame.type == Protocol.HOST_ERROR) {
            appendLog("固件错误：" + frame.json().toString());
        }
    }

    private void handleApp(Protocol.AppFrame frame) {
        switch (frame.kind) {
            case Protocol.APP_CHAT: {
                String nickname = frame.json.optString("nickname", "对端");
                String text = frame.json.optString("text", "");
                appendLog(nickname + "：" + text);
                break;
            }
            case Protocol.APP_LLM_START:
                appendLog("AI：");
                break;
            case Protocol.APP_LLM_DELTA: {
                String part = new String(frame.data, StandardCharsets.UTF_8);
                aiBuffer.append(part);
                appendRaw(part);
                break;
            }
            case Protocol.APP_LLM_DONE:
                appendLog("");
                appendLog("[模型完成]");
                break;
            case Protocol.APP_LLM_ERROR:
                appendLog("模型错误：" + frame.json.optString("message", "未知错误"));
                break;
            case Protocol.APP_PRESENCE: {
                String peer = frame.json.optString("nickname", "在线");
                JSONObject llm = frame.json.optJSONObject("llm");
                String model = llm == null ? "" : llm.optString("model", "");
                runOnUiThread(() -> {
                    statusView.setText("已连接 · 对端 " + peer + (model.isEmpty() ? "" : " · " + model));
                    statusView.setTextColor(GREEN);
                });
                break;
            }
            default:
                break;
        }
    }

    private void appendLog(String line) {
        runOnUiThread(() -> {
            if (logView.length() > 0) {
                logView.append("\n");
            }
            logView.append(line);
            scrollToBottom();
        });
    }

    private void appendRaw(String text) {
        runOnUiThread(() -> {
            logView.append(text);
            scrollToBottom();
        });
    }

    private void scrollToBottom() {
        logScroll.post(() -> logScroll.fullScroll(View.FOCUS_DOWN));
    }

    private void registerUsbReceiver() {
        usbReceiver = new BroadcastReceiver() {
            @Override
            public void onReceive(Context context, Intent intent) {
                if (!ACTION_USB_PERMISSION.equals(intent.getAction())) {
                    return;
                }
                UsbDevice device = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
                boolean granted = intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false);
                if (granted && device != null) {
                    pendingDevice = device;
                    openDevice(device);
                } else {
                    appendLog("USB 权限被拒绝");
                }
            }
        };
        IntentFilter filter = new IntentFilter(ACTION_USB_PERMISSION);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(usbReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(usbReceiver, filter);
        }
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        if (link != null) {
            link.close();
            link = null;
        }
        if (usbReceiver != null) {
            try {
                unregisterReceiver(usbReceiver);
            } catch (IllegalArgumentException ignored) {
            }
            usbReceiver = null;
        }
        super.onDestroy();
    }
}
