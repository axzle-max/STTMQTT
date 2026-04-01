import speech_recognition as sr
import sounddevice as sd
import numpy as np
import requests
import io
import wave

# --- CONFIGURATION ---
# PASTE YOUR WEB APP URL BETWEEN THE QUOTES BELOW
WEB_APP_URL = "https://script.google.com/macros/s/AKfycbzc5Umhys1vvG9k1TaUf9d2PYU2P69FdvzfHqCsp7LR27V64FxDVl_ERcElb1xuzYHgJw/exec"

def listen_and_export():
    recognizer = sr.Recognizer()
    fs = 44100  # Sample rate
    seconds = 5 # How long to listen each time

    print("\n[STATUS] System Online. Listening for your voice...")

    try:
        while True:
            print("\nListening...")
            # Record audio using sounddevice (most stable for 3.14)
            recording = sd.rec(int(seconds * fs), samplerate=fs, channels=1, dtype='int16')
            sd.wait()
            
            # Convert recording to a format the speech engine understands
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
                # Turn voice into text using Google's free engine
                text = recognizer.recognize_google(audio_data)
                print(f"Captured: {text}")

                # Send the text to your Google Sheet via the Web App
                response = requests.get(WEB_APP_URL, params={'data': text})
                
                if response.status_code == 200:
                    print("Successfully sent to Google Sheet!")
                
            except sr.UnknownValueError:
                print("Could not understand audio.")
            except Exception as e:
                print(f"Error: {e}")

    except KeyboardInterrupt:
        print("\nStopping...")

if __name__ == "__main__":
    listen_and_export()