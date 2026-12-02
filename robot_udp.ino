#include <WiFiS3.h>
#include <WiFiUDP.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "wifi_helper.h"

// Replace this with your laptop's IPv4 address from ipconfig.
const char* LAPTOP_IP = "192.168.4.2";

const int CMD_PORT = 5001;
const int TELEM_PORT = 5002;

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

void parseCommand(char* packet) {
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

      Serial.print("Motor command: ");
      Serial.print(leftSpeed);
      Serial.print(", ");
      Serial.println(rightSpeed);
    }
  }
}

void sendTelemetry() {
  char buf[64];

  noInterrupts();
  long l = ticksLeft;
  long r = ticksRight;
  interrupts();

  snprintf(buf, sizeof(buf), "ENC,%ld,%ld", l, r);

  udp.beginPacket(LAPTOP_IP, TELEM_PORT);
  udp.write((uint8_t*)buf, strlen(buf));
  udp.endPacket();
}

void setup() {
  Serial.begin(115200);
  delay(2000);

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

  Serial.println("Ready.");
}

void loop() {
  int packetSize = udp.parsePacket();

  if (packetSize > 0) {
    int len = udp.read(packetBuffer, sizeof(packetBuffer) - 1);

    if (len > 0) {
      packetBuffer[len] = '\0';

      Serial.print("Received UDP packet: ");
      Serial.println(packetBuffer);

      parseCommand(packetBuffer);
    }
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
