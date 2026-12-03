#include <WiFiS3.h>
#include <WiFiUDP.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "wifi_helper.h"

// Hotspot mode: the robot joins your phone hotspot (see wifi_helper.h and
// arduino_secrets.h). No laptop IP needed: the robot sends telemetry back
// to whichever computer sent it the most recent packet, and the Python
// scripts find the robot's IP automatically.

const int CMD_PORT = 5001;
const int TELEM_PORT = 5002;

// Set to true to print every packet to Serial Monitor (slows the loop).
const bool DEBUG_SERIAL = false;

// Motor pins
#define LEFT_IN1_PIN  4
#define LEFT_IN2_PIN  5
#define LEFT_EN_PIN   6
#define RIGHT_IN1_PIN 12
#define RIGHT_IN2_PIN 13
#define RIGHT_EN_PIN  11

// Encoder pins
#define ENC_LEFT_A  2
#define ENC_LEFT_B  A0
#define ENC_RIGHT_A 3
#define ENC_RIGHT_B 8

volatile long ticksLeft = 0;
volatile long ticksRight = 0;

WiFiUDP udp;
char packetBuffer[64];

// Address of the laptop, learned from the packets it sends.
IPAddress laptopIP;
bool haveLaptop = false;

unsigned long lastCmdTime = 0;
const unsigned long CMD_TIMEOUT_MS = 500;

unsigned long lastTelemTime = 0;
const unsigned long TELEM_INTERVAL_MS = 50;

void leftEncoderISR() {
  if (digitalRead(ENC_LEFT_B) == HIGH) ticksLeft++;
  else ticksLeft--;
}

void rightEncoderISR() {
  if (digitalRead(ENC_RIGHT_B) == HIGH) ticksRight++;
  else ticksRight--;
}

void setMotors(int leftSpeed, int rightSpeed) {
  leftSpeed = constrain(leftSpeed, -255, 255);
  rightSpeed = constrain(rightSpeed, -255, 255);

  // Original motor direction logic
  digitalWrite(LEFT_IN1_PIN, leftSpeed >= 0 ? LOW : HIGH);
  digitalWrite(LEFT_IN2_PIN, leftSpeed >= 0 ? HIGH : LOW);
  analogWrite(LEFT_EN_PIN, abs(leftSpeed));

  digitalWrite(RIGHT_IN1_PIN, rightSpeed >= 0 ? HIGH : LOW);
  digitalWrite(RIGHT_IN2_PIN, rightSpeed >= 0 ? LOW : HIGH);
  analogWrite(RIGHT_EN_PIN, abs(rightSpeed));
}

void stopMotors() {
  analogWrite(LEFT_EN_PIN, 0);
  analogWrite(RIGHT_EN_PIN, 0);

  digitalWrite(LEFT_IN1_PIN, LOW);
  digitalWrite(LEFT_IN2_PIN, LOW);
  digitalWrite(RIGHT_IN1_PIN, LOW);
  digitalWrite(RIGHT_IN2_PIN, LOW);
}

// Answer a PING straight back to the sender, so Python knows the
// robot is reachable before it starts driving.
void sendPong() {
  udp.beginPacket(udp.remoteIP(), udp.remotePort());
  udp.write((const uint8_t*)"PONG", 4);
  udp.endPacket();
}

void parseCommand(char* packet) {
  if (strncmp(packet, "PING", 4) == 0) {
    sendPong();
    return;
  }

  if (strncmp(packet, "STOP", 4) == 0) {
    stopMotors();
    lastCmdTime = millis();
    return;
  }

  if (strncmp(packet, "MOTOR,", 6) == 0) {
    int leftSpeed = 0;
    int rightSpeed = 0;

    int matched = sscanf(
      packet, "MOTOR,%d,%d", &leftSpeed, &rightSpeed
    );

    if (matched == 2) {
      setMotors(leftSpeed, rightSpeed);
      lastCmdTime = millis();

      if (DEBUG_SERIAL) {
        Serial.print("Motor command: ");
        Serial.print(leftSpeed);
        Serial.print(", ");
        Serial.println(rightSpeed);
      }
    }
  }
}

void sendTelemetry() {
  if (!haveLaptop) return;  // nobody has talked to us yet

  char buf[64];

  noInterrupts();
  long l = ticksLeft;
  long r = ticksRight;
  interrupts();

  snprintf(buf, sizeof(buf), "ENC,%ld,%ld", l, r);

  udp.beginPacket(laptopIP, TELEM_PORT);
  udp.write((uint8_t*)buf, strlen(buf));
  udp.endPacket();
}

void setup() {
  Serial.begin(115200);
  // Give Serial Monitor time to open so the startup messages are not missed.
  delay(1500);

  Serial.println("Arduino UNO R4 WiFi UDP Robot Controller");

  pinMode(LEFT_IN1_PIN, OUTPUT);
  pinMode(LEFT_IN2_PIN, OUTPUT);
  pinMode(LEFT_EN_PIN, OUTPUT);
  pinMode(RIGHT_IN1_PIN, OUTPUT);
  pinMode(RIGHT_IN2_PIN, OUTPUT);
  pinMode(RIGHT_EN_PIN, OUTPUT);

  stopMotors();

  pinMode(ENC_LEFT_A, INPUT_PULLUP);
  pinMode(ENC_LEFT_B, INPUT_PULLUP);
  pinMode(ENC_RIGHT_A, INPUT_PULLUP);
  pinMode(ENC_RIGHT_B, INPUT_PULLUP);

  attachInterrupt(
    digitalPinToInterrupt(ENC_LEFT_A), leftEncoderISR, RISING
  );
  attachInterrupt(
    digitalPinToInterrupt(ENC_RIGHT_A), rightEncoderISR, RISING
  );

  connectToWiFi();
  printWiFiInfo();

  udp.begin(CMD_PORT);
  lastCmdTime = millis();

  Serial.println("Ready. Put the laptop on the same hotspot, then run the Python script.");
}

unsigned long lastInfoPrint = 0;

void loop() {
  // Hotspot dropped? Stop, reconnect, and start listening again.
  if (wifiLost()) {
    stopMotors();
    Serial.println("Hotspot connection lost, reconnecting...");
    connectToWiFi();
    printWiFiInfo();
    udp.stop();
    udp.begin(CMD_PORT);
    haveLaptop = false;
  }

  // Until a laptop connects, repeat the IP every 5 s so it shows up
  // even if Serial Monitor was opened late.
  if (!haveLaptop && millis() - lastInfoPrint > 5000) {
    Serial.print("Waiting for laptop. Robot IP: ");
    Serial.println(WiFi.localIP());
    lastInfoPrint = millis();
  }

  // Read EVERY waiting packet, not just one. Otherwise commands queue up
  // and the robot reacts to old commands (feels laggy).
  while (udp.parsePacket() > 0) {
    laptopIP = udp.remoteIP();
    haveLaptop = true;

    int len = udp.read(packetBuffer, sizeof(packetBuffer) - 1);
    if (len <= 0) continue;
    packetBuffer[len] = '\0';

    if (DEBUG_SERIAL) {
      Serial.print("Received UDP packet: ");
      Serial.println(packetBuffer);
    }

    parseCommand(packetBuffer);
  }

  // Stop the robot if commands stop arriving.
  if (millis() - lastCmdTime > CMD_TIMEOUT_MS) {
    stopMotors();
  }

  // Send encoder telemetry every 50 ms.
  if (millis() - lastTelemTime >= TELEM_INTERVAL_MS) {
    sendTelemetry();
    lastTelemTime = millis();
  }
}
