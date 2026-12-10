/*
  FloodSentinel Node Firmware
  Board: AI Thinker ESP32-CAM with MB USB programmer
  DevFest Sri Lanka 2026 - Sustainability Track

  Features:
  1. HC-SR04 ultrasonic sensor with median of 5 pulseIn samples.
  2. OV2640 camera capturing VGA JPEG frames.
  3. Active buzzer & onboard high-power Flash LED (beacon).
  4. Non-Volatile Storage (NVS) for storing red alert threshold locally.
  5. Offline Local Failsafe:
     If backend is unreachable > 60 seconds and local water level >= RED threshold,
     the node autonomously drives buzzer and beacon to alert nearby residents!
  6. Auto-reconnecting Wi-Fi with non-blocking watchdog.
*/

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include "esp_camera.h"

// Check for user credentials
#if __has_include("secrets.h")
  #include "secrets.h"
#else
  #include "secrets.example.h"
#endif

// Pin Definitions for AI Thinker ESP32-CAM
#define PIN_TRIG        13
#define PIN_ECHO        14  // Echo divided: 1k series, 2k to GND
#define PIN_BUZZER      15  // Active buzzer
#define PIN_BEACON_LED  4   // Onboard bright flash LED

// OV2640 Camera Pinout for AI Thinker
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27
#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

// Timing & State variables
Preferences prefs;
unsigned long lastReadingTime = 0;
unsigned long lastCommandTime = 0;
unsigned long lastFrameTime = 0;
unsigned long lastBackendContactTime = 0;

float cached_red_threshold_cm = 80.0;
float sensor_height_cm = 100.0;

String beacon_state = "OFF";   // OFF, SLOW, FAST, STEADY
String buzzer_pattern = "OFF"; // OFF, SLOW, FAST
bool capture_frame_requested = false;
int telemetry_interval_ms = 10000;

// Camera initialization
bool initCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = FRAMESIZE_VGA;
  config.jpeg_quality = 12;
  config.fb_count = 1;

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("[CAMERA] Init failed with error 0x%x\n", err);
    return false;
  }
  Serial.println("[CAMERA] OV2640 initialized successfully.");
  return true;
}

// Median of 5 readings from HC-SR04
float readUltrasonicMedian() {
  float readings[5];
  for (int i = 0; i < 5; i++) {
    digitalWrite(PIN_TRIG, LOW);
    delayMicroseconds(2);
    digitalWrite(PIN_TRIG, HIGH);
    delayMicroseconds(10);
    digitalWrite(PIN_TRIG, LOW);

    // Timeout at 30ms (~500 cm)
    long duration = pulseIn(PIN_ECHO, HIGH, 30000);
    if (duration == 0) {
      readings[i] = 400.0;
    } else {
      readings[i] = (duration * 0.0343) / 2.0;
    }
    delay(15);
  }

  // Bubble sort to find median
  for (int i = 0; i < 4; i++) {
    for (int j = i + 1; j < 5; j++) {
      if (readings[i] > readings[j]) {
        float tmp = readings[i];
        readings[i] = readings[j];
        readings[j] = tmp;
      }
    }
  }
  return readings[2];
}

void updateActuators() {
  unsigned long now = millis();

  // Buzzer Pattern Handling
  if (buzzer_pattern == "FAST") {
    digitalWrite(PIN_BUZZER, (now % 300 < 150) ? HIGH : LOW);
  } else if (buzzer_pattern == "SLOW") {
    digitalWrite(PIN_BUZZER, (now % 1200 < 200) ? HIGH : LOW);
  } else {
    digitalWrite(PIN_BUZZER, LOW);
  }

  // Beacon LED Handling
  if (beacon_state == "FAST") {
    digitalWrite(PIN_BEACON_LED, (now % 300 < 150) ? HIGH : LOW);
  } else if (beacon_state == "SLOW") {
    digitalWrite(PIN_BEACON_LED, (now % 1200 < 300) ? HIGH : LOW);
  } else if (beacon_state == "STEADY") {
    digitalWrite(PIN_BEACON_LED, HIGH);
  } else {
    digitalWrite(PIN_BEACON_LED, LOW);
  }
}

void postReading(float distance_cm) {
  if (WiFi.status() != WL_CONNECTED) return;

  HTTPClient http;
  String url = String(BACKEND_BASE_URL) + "/api/readings";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");

  StaticJsonDocument<200> doc;
  doc["node_id"] = NODE_ID;
  doc["distance_cm"] = distance_cm;
  doc["is_simulated"] = false;

  String body;
  serializeJson(doc, body);

  int code = http.POST(body);
  if (code == 200) {
    lastBackendContactTime = millis();
    Serial.printf("[HTTP] Reading posted: %.1f cm (HTTP %d)\n", distance_cm, code);
  } else {
    Serial.printf("[HTTP] POST reading failed: %d\n", code);
  }
  http.end();
}

void postCameraFrame() {
  if (WiFi.status() != WL_CONNECTED) return;

  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    Serial.println("[CAMERA] Capture failed");
    return;
  }

  HTTPClient http;
  String url = String(BACKEND_BASE_URL) + "/api/frames";
  http.begin(url);

  String boundary = "----ESP32Boundary7MA4YWxkTrZu0gW";
  http.addHeader("Content-Type", "multipart/form-data; boundary=" + boundary);

  String head = "--" + boundary + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"capture.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n";
  String tail = "\r\n--" + boundary + "\r\nContent-Disposition: form-data; name=\"node_id\"\r\n\r\n" + String(NODE_ID) + "\r\n--" + boundary + "--\r\n";

  size_t totalLen = head.length() + fb->len + tail.length();
  uint8_t *payload = (uint8_t *)malloc(totalLen);
  if (payload) {
    memcpy(payload, head.c_str(), head.length());
    memcpy(payload + head.length(), fb->buf, fb->len);
    memcpy(payload + head.length() + fb->len, tail.c_str(), tail.length());

    int code = http.POST(payload, totalLen);
    Serial.printf("[CAMERA] Frame sent: %d bytes (HTTP %d)\n", fb->len, code);
    free(payload);
  }
  esp_camera_fb_return(fb);
  http.end();
}

void pollCommand() {
  if (WiFi.status() != WL_CONNECTED) return;

  HTTPClient http;
  String url = String(BACKEND_BASE_URL) + "/api/nodes/" + String(NODE_ID) + "/command";
  http.begin(url);

  int code = http.GET();
  if (code == 200) {
    lastBackendContactTime = millis();
    String resp = http.getString();
    StaticJsonDocument<300> doc;
    deserializeJson(doc, resp);

    beacon_state = doc["beacon_state"] | "OFF";
    buzzer_pattern = doc["buzzer_pattern"] | "OFF";
    capture_frame_requested = doc["capture_frame"] | false;
    telemetry_interval_ms = (doc["interval_s"] | 10) * 1000;

    float new_red = doc["red_threshold_cm"] | 80.0;
    if (abs(new_red - cached_red_threshold_cm) > 0.5) {
      cached_red_threshold_cm = new_red;
      prefs.putFloat("red_cm", new_red);
      Serial.printf("[NVS] Saved new red threshold: %.1f cm\n", new_red);
    }
  }
  http.end();
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n--- FloodSentinel Node Initializing ---");

  // Actuator pins
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_BEACON_LED, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  digitalWrite(PIN_BEACON_LED, LOW);

  // Load NVS config
  prefs.begin("floodsentinel", false);
  cached_red_threshold_cm = prefs.getFloat("red_cm", 80.0);
  Serial.printf("[NVS] Local failsafe RED threshold: %.1f cm\n", cached_red_threshold_cm);

  // Init Camera
  initCamera();

  // Connect Wi-Fi
  Serial.printf("[WIFI] Connecting to %s...\n", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED && tries < 20) {
    delay(500);
    Serial.print(".");
    tries++;
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\n[WIFI] Connected! IP: %s\n", WiFi.localIP().toString().c_str());
    lastBackendContactTime = millis();
  } else {
    Serial.println("\n[WIFI] Initial connection failed. Operating in standalone mode.");
  }
}

void loop() {
  unsigned long now = millis();

  // Auto-reconnect Wi-Fi
  if (WiFi.status() != WL_CONNECTED && (now % 10000 < 50)) {
    WiFi.reconnect();
  }

  // 1. Telemetry Reading
  float current_distance = 0.0;
  if (now - lastReadingTime >= telemetry_interval_ms) {
    lastReadingTime = now;
    current_distance = readUltrasonicMedian();
    postReading(current_distance);
  }

  // 2. Command Polling
  if (now - lastCommandTime >= 5000) {
    lastCommandTime = now;
    pollCommand();
  }

  // 3. Frame Capture (every 60s or on demand)
  if ((now - lastFrameTime >= 60000) || capture_frame_requested) {
    lastFrameTime = now;
    capture_frame_requested = false;
    postCameraFrame();
  }

  // 4. Autonomous Local Failsafe:
  // If backend unreachable > 60 seconds AND local water level >= cached RED threshold:
  // Trigger local loud beacon and buzzer alarm immediately!
  float local_level = sensor_height_cm - current_distance;
  if ((now - lastBackendContactTime > 60000) && (local_level >= cached_red_threshold_cm)) {
    beacon_state = "FAST";
    buzzer_pattern = "FAST";
  }

  // Update physical actuators
  updateActuators();
  delay(20);
}
