#ifndef SECRETS_EXAMPLE_H
#define SECRETS_EXAMPLE_H

// Copy this file to secrets.h and replace with your local 2.4GHz Wi-Fi details.
// Note: ESP32-CAM only supports 2.4 GHz networks (no 5 GHz).

#define WIFI_SSID "Your_2_4GHz_WiFi_SSID"
#define WIFI_PASS "Your_WiFi_Password"

// IP address of your laptop running the FloodSentinel backend on port 8000
// E.g.: "http://192.168.1.50:8000"
#define BACKEND_BASE_URL "http://192.168.1.100:8000"

#define NODE_ID "node_01"

#endif // SECRETS_EXAMPLE_H
