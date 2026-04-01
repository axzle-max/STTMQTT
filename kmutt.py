import pyaudio
import wave
import sys

# --- Settings ---
# If you have multiple mics, change input_device_index
DEVICE_INDEX = None # Set to an integer (e.g., 1) if 'None' doesn't work
CHUNK = 1024
FORMAT = pyaudio.paInt16
CHANNELS = 1  # Most USB mics are mono
RATE = 44100
OUTPUT_FILENAME = "pi_record.wav"

p = pyaudio.PyAudio()

try:
    stream = p.open(format=FORMAT,
                    channels=CHANNELS,
                    rate=RATE,
                    input=True,
                    input_device_index=DEVICE_INDEX,
                    frames_per_buffer=CHUNK)

    print("🔴 Recording... Press Ctrl+C to stop.")
    frames = []

    while True:
        data = stream.read(CHUNK, exception_on_overflow=False)
        frames.append(data)

except KeyboardInterrupt:
    print("\n\nFinished recording.")

except Exception as e:
    print(f"Error: {e}")

finally:
    # Cleanup
    stream.stop_stream()
    stream.close()
    p.terminate()

    # Save to file
    with wave.open(OUTPUT_FILENAME, 'wb') as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(p.get_sample_size(FORMAT))
        wf.setframerate(RATE)
        wf.writeframes(b''.join(frames))
    
    print(f"File saved as {OUTPUT_FILENAME}")