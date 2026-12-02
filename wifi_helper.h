#ifndef WIFI_HELPER_H
#define WIFI_HELPER_H

#include <WiFiS3.h>

// ---------------- Robot access point settings ----------------
// The robot creates its own WiFi network. Join it from the laptop
// (and the phone, if it streams the camera) before running Python.
const char* AP_SSID = "Robot_AP";
const char* AP_PASSWORD = "RobotDrive123";  // must be at least 8 characters

// WiFi channel 1, 6 or 11. If connecting is slow or drops, try another
// channel: a crowded channel (lots of nearby routers) slows everything.
const uint8_t AP_CHANNEL = 6;

// Fixed robot address, so the Python scripts never need to change.
const IPAddress AP_IP(192, 168, 4, 1);
// -------------------------------------------------------------

// Starts the access point. Retries instead of hanging forever.
void connectToWiFi() {
  if (WiFi.status() == WL_NO_MODULE) {
    Serial.println("WiFi module not found. Update the firmware: Tools > Firmware Updater.");
    while (true) delay(1000);
  }

  WiFi.config(AP_IP);  // must be called before beginAP()

  int attempt = 0;
  while (true) {
    attempt++;
    Serial.print("Starting access point (attempt ");
    Serial.print(attempt);
    Serial.println(")...");

    if (WiFi.beginAP(AP_SSID, AP_PASSWORD, AP_CHANNEL) == WL_AP_LISTENING) {
      Serial.println("Access point started.");
      return;
    }

    Serial.println("Failed to start access point, retrying...");
    WiFi.end();
    delay(500);
  }
}

void printWiFiInfo() {
  Serial.print("Network name: ");
  Serial.println(AP_SSID);
  Serial.print("Channel: ");
  Serial.println(AP_CHANNEL);
  Serial.print("Robot IP address: ");
  Serial.println(AP_IP);
}

#endif
