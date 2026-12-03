#ifndef WIFI_HELPER_H
#define WIFI_HELPER_H

#include <WiFiS3.h>
#include "arduino_secrets.h"  // SECRET_SSID / SECRET_PASS = your phone hotspot

// ---------------- Phone hotspot mode ----------------
// The robot joins your phone's hotspot. The laptop joins the same hotspot.
// The UNO R4 WiFi only supports 2.4 GHz:
//   iPhone:  Settings > Personal Hotspot > turn ON "Maximize Compatibility"
//   Android: Hotspot settings > AP band > 2.4 GHz
// The Python scripts find the robot's IP address automatically.
// -----------------------------------------------------

// Joins the hotspot. Keeps retrying until it works.
void connectToWiFi() {
  if (WiFi.status() == WL_NO_MODULE) {
    Serial.println("WiFi module not found. Update the firmware: Tools > Firmware Updater.");
    while (true) delay(1000);
  }

  while (true) {
    Serial.print("Connecting to hotspot \"");
    Serial.print(SECRET_SSID);
    Serial.println("\"...");

    WiFi.begin(SECRET_SSID, SECRET_PASS);

    // Wait up to 10 s for a connection AND a real IP address.
    unsigned long start = millis();
    while (millis() - start < 10000) {
      if (WiFi.status() == WL_CONNECTED && WiFi.localIP()[0] != 0) {
        Serial.println("Connected to hotspot.");
        return;
      }
      delay(200);
    }

    Serial.println("Not connected yet. Check: hotspot ON, name/password in");
    Serial.println("arduino_secrets.h, and hotspot set to 2.4 GHz. Retrying...");
    WiFi.disconnect();
    delay(500);
  }
}

void printWiFiInfo() {
  Serial.print("Hotspot: ");
  Serial.println(SECRET_SSID);
  Serial.print("Robot IP address: ");
  Serial.println(WiFi.localIP());
  Serial.print("Signal strength (RSSI): ");
  Serial.print(WiFi.RSSI());
  Serial.println(" dBm  (above -70 is good)");
}

// Call often from loop(). Checks the connection every 2 s and returns
// true if the hotspot connection was lost.
bool wifiLost() {
  static unsigned long lastCheck = 0;
  if (millis() - lastCheck < 2000) return false;
  lastCheck = millis();
  return WiFi.status() != WL_CONNECTED;
}

#endif
