package com.warmlink.android;

import android.hardware.usb.UsbConstants;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbEndpoint;
import android.hardware.usb.UsbInterface;
import android.hardware.usb.UsbManager;

/**
 * Minimal Android USB host CDC-ACM transport for ESP32-S3 native USB.
 * CH340/CP210x/FTDI are intentionally not claimed here: those are vendor
 * protocols and need their own drivers.
 */
final class UsbCdcLink {
    interface Listener {
        void onStatus(String message, boolean connected);

        void onBytes(byte[] data);
    }

    private final UsbManager manager;
    private final UsbDevice device;
    private final Listener listener;
    private UsbDeviceConnection connection;
    private UsbInterface commInterface;
    private UsbInterface dataInterface;
    private UsbEndpoint endpointIn;
    private UsbEndpoint endpointOut;
    private Thread reader;
    private volatile boolean running;

    UsbCdcLink(UsbManager manager, UsbDevice device, Listener listener) {
        this.manager = manager;
        this.device = device;
        this.listener = listener;
    }

    static boolean isCdcDevice(UsbDevice device) {
        for (int i = 0; i < device.getInterfaceCount(); i++) {
            UsbInterface item = device.getInterface(i);
            if (item.getInterfaceClass() == UsbConstants.USB_CLASS_COMM
                    || item.getInterfaceClass() == UsbConstants.USB_CLASS_CDC_DATA) {
                return true;
            }
        }
        return false;
    }

    boolean open() {
        if (running) {
            return true;
        }
        for (int i = 0; i < device.getInterfaceCount(); i++) {
            UsbInterface item = device.getInterface(i);
            if (item.getInterfaceClass() == UsbConstants.USB_CLASS_COMM) {
                commInterface = item;
            } else if (item.getInterfaceClass() == UsbConstants.USB_CLASS_CDC_DATA) {
                dataInterface = item;
            }
        }
        if (dataInterface == null) {
            listener.onStatus("不是 CDC-ACM 设备（请使用核心板原生 USB 口）", false);
            return false;
        }
        for (int i = 0; i < dataInterface.getEndpointCount(); i++) {
            UsbEndpoint endpoint = dataInterface.getEndpoint(i);
            if (endpoint.getType() != UsbConstants.USB_ENDPOINT_XFER_BULK) {
                continue;
            }
            if (endpoint.getDirection() == UsbConstants.USB_DIR_IN) {
                endpointIn = endpoint;
            } else {
                endpointOut = endpoint;
            }
        }
        if (endpointIn == null || endpointOut == null) {
            listener.onStatus("CDC 接口缺少批量端点", false);
            return false;
        }
        connection = manager.openDevice(device);
        if (connection == null) {
            listener.onStatus("系统拒绝打开 USB 设备", false);
            return false;
        }
        if (commInterface != null) {
            connection.claimInterface(commInterface, true);
            configureLine(commInterface);
        }
        if (!connection.claimInterface(dataInterface, true)) {
            listener.onStatus("无法占用 CDC 数据接口", false);
            connection.close();
            connection = null;
            return false;
        }
        configureLine(dataInterface);
        running = true;
        reader = new Thread(this::readLoop, "warmlink-usb-reader");
        reader.setDaemon(true);
        reader.start();
        listener.onStatus("USB CDC 已打开", true);
        return true;
    }

    private void configureLine(UsbInterface usbInterface) {
        if (connection == null) {
            return;
        }
        // 921600 bps, 1 stop bit, no parity, 8 data bits.
        byte[] coding = new byte[]{0x00, 0x0E, 0x10, 0x00, 0x00, 0x00, 0x08};
        connection.controlTransfer(0x21, 0x20, 0, usbInterface.getId(), coding, coding.length, 1000);
        connection.controlTransfer(0x21, 0x22, 0x03, usbInterface.getId(), null, 0, 1000);
    }

    boolean isOpen() {
        return running && connection != null;
    }

    synchronized boolean write(byte[] data) {
        if (!isOpen() || data == null || data.length == 0) {
            return false;
        }
        int offset = 0;
        while (offset < data.length) {
            int sent = connection.bulkTransfer(endpointOut, data, offset, data.length - offset, 2000);
            if (sent <= 0) {
                listener.onStatus("USB 写失败，连接可能已断开", false);
                return false;
            }
            offset += sent;
        }
        return true;
    }

    private void readLoop() {
        byte[] buffer = new byte[4096];
        while (running) {
            int count = connection.bulkTransfer(endpointIn, buffer, buffer.length, 500);
            if (count > 0) {
                byte[] chunk = new byte[count];
                System.arraycopy(buffer, 0, chunk, 0, count);
                listener.onBytes(chunk);
            } else if (count < 0) {
                // Timeouts are normal; a persistent failure is caught on write.
                try {
                    Thread.sleep(10);
                } catch (InterruptedException ignored) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
        }
    }

    void close() {
        running = false;
        if (reader != null) {
            try {
                reader.join(800);
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
            reader = null;
        }
        if (connection != null) {
            if (dataInterface != null) {
                connection.releaseInterface(dataInterface);
            }
            if (commInterface != null) {
                connection.releaseInterface(commInterface);
            }
            connection.close();
            connection = null;
        }
        listener.onStatus("USB 已断开", false);
    }
}
