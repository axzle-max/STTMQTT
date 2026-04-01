import speech_recognition as sr
import sounddevice as sd
import numpy as np
import requests
import io
import wave
import paho.mqtt.client as mqtt # The MQTT "sender" tool

# --- CONFIGURATION ---
WEB_APP_URL = "https://script.google.com/macros/s/AKfycbzc5Umhys1vvG9k1TaUf9d2PYU2P69FdvzfHqCsp7LR27V64FxDVl_ERcElb1xuzYHgJw/exec"

# MQTT Setup
MQTT_BROKER = "broker.hivemq.com" # A free public server
MQTT_PORT = 1883
MQTT_TOPIC = "esp32/to/robot"

# Initialize MQTT Client
mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

def listen_and_export():
    recognizer = sr.Recognizer()
    fs = 44100 
    seconds = 5 

    # Connect to the MQTT Server
    try:
        mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
        mqtt_client.loop_start() # Keeps the connection alive in the background
        print(f"[STATUS] Connected to MQTT Broker: {MQTT_BROKER}")
    except Exception as e:
        print(f"[ERROR] MQTT Connection failed: {e}")

    print("\n[STATUS] System Online. Listening for your voice...")

    try:
        while True:
            print("\nListening...")
            recording = sd.rec(int(seconds * fs), samplerate=fs, channels=1, dtype='int16')
            sd.wait()
            
            byte_io = io.BytesIO()
            with wave.open(byte_io, 'wb') as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(fs)
                wav_file.writeframes(recording.tobytes())
            
            byte_io.seek(0)
            with sr.AudioFile(byte_io) as source:
                audio_data = recognizer.record(source)

            try:
                text = recognizer.recognize_google(audio_data)
                print(f"Captured: {text}")

                # 1. Send to Google Sheet
                requests.get(WEB_APP_URL, params={'data': text})
                print("✅ Sent to Google Sheet")

                # 2. Send to MQTT (The Robot)
                mqtt_client.publish(MQTT_TOPIC, text)
                print(f"📡 Sent to MQTT Topic: {MQTT_TOPIC}")
                
            except sr.UnknownValueError:
                print("❓ Could not understand audio.")
            except Exception as e:
                print(f"❌ Error: {e}")

    except KeyboardInterrupt:
        print("\nStopping...")
        mqtt_client.loop_stop()
        mqtt_client.disconnect()

if __name__ == "__main__":
    listen_and_export()