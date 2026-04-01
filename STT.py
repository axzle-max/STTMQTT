import speech_recognition as sr
import sounddevice as sd
import numpy as np
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import paho.mqtt.client as mqtt
import time
import io
import wave

# --- CONFIGURATION ---
SHEET_NAME = "SpeechToTextLog"
JSON_KEYFILE = "credentials.json"
MQTT_BROKER = "broker.hivemq.com"
MQTT_TOPIC = "home/speech/text"

# Google Sheets Setup
scope = ["https://docs.google.com/spreadsheets/d/1bG_3_cxGMgNpvGA7lpZn3Qf7QoiaZydEHJyF3EQ5yzE/edit?usp=sharing"  ]
creds = ServiceAccountCredentials.from_json_keyfile_name(JSON_KEYFILE, scope)
client = gspread.authorize(creds)
sheet = client.open(SHEET_NAME).sheet1 

# MQTT Setup
mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
mqtt_client.connect(MQTT_BROKER, 1883, 60)

def listen_and_export():
    recognizer = sr.Recognizer()
    fs = 44100  # Sample rate
    seconds = 5  # Duration of each "listening" chunk

    print("\n[STATUS] System Ready.")
    print(">>> LISTENING FOR SPEECH AND EXPORTING REAL-TIME <<<")
    
    mqtt_client.loop_start()

    try:
        while True:
            print("\nListening...")
            # Record audio from default mic using sounddevice
            recording = sd.rec(int(seconds * fs), samplerate=fs, channels=1, dtype='int16')
            sd.wait()  # Wait until recording is finished
            
            # Convert the recording to an AudioData object
            byte_io = io.BytesIO()
            with wave.open(byte_io, 'wb') as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2) # 16-bit
                wav_file.setframerate(fs)
                wav_file.writeframes(recording.tobytes())
            
            byte_io.seek(0)
            with sr.AudioFile(byte_io) as source:
                audio_data = recognizer.record(source)

            try:
                # Speech to Text
                text = recognizer.recognize_google(audio_data)
                timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
                print(f"Captured: {text}")

                # Export
                sheet.append_row([timestamp, text])
                mqtt_client.publish(MQTT_TOPIC, text)
                
            except sr.UnknownValueError:
                print("Could not understand audio")
            except sr.RequestError as e:
                print(f"API Error; {e}")

    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        mqtt_client.loop_stop()

if __name__ == "__main__":
    print("Start")
    
    listen_and_export()