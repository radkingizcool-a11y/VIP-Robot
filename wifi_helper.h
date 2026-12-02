
#ifndef WIFI_HELPER_H
#define WIFI_HELPER_H

#include <WiFiS3.h>

// Access point credentials
const char* AP_SSID = "Robot_AP";
const char* AP_PASSWORD = "RobotDrive123";

void connectToWiFi() {
  Serial.println("Starting robot Wi-Fi access point...");

  int status = WiFi.beginAP(AP_SSID, AP_PASSWORD);

  if (status != WL_AP_LISTENING) {
    Serial.println("Failed to start access point!");

    while (true) {
      delay(1000);
    }
  }

  delay(1000);

  Serial.println("Robot Wi-Fi network started!");
}

void printWiFiInfo() {
  Serial.print("Network name: ");
  Serial.println(AP_SSID);

  Serial.print("Arduino IP address: ");
  Serial.println(WiFi.localIP());
}

#endif
