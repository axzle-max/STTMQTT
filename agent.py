#!/usr/bin/env python3
"""
Autonomous Task Agent — Voice goal → Claude plans steps → MQTT commands sent to robot.

Usage:
    export ANTHROPIC_API_KEY=sk-...
    python agent.py
"""

import time
import io
import wave

import anthropic
import speech_recognition as sr
import sounddevice as sd
import paho.mqtt.client as mqtt

# --- CONFIGURATION ---
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_COMMAND_TOPIC = "esp32/to/robot"
MQTT_FEEDBACK_TOPIC = "esp32/from/robot"
LISTEN_SECONDS = 5
SAMPLE_RATE = 44100
MODEL = "claude-sonnet-4-6"

# --- TOOL DEFINITIONS FOR CLAUDE ---
TOOLS = [
    {
        "name": "send_mqtt_command",
        "description": (
            "Send a command to the robot via MQTT. "
            "Common payloads: 'forward', 'backward', 'left', 'right', 'stop', "
            "'arm_up', 'arm_down', 'grab', 'release', 'ping'. "
            "You can also send custom JSON strings for complex commands."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "payload": {
                    "type": "string",
                    "description": "The command to send (e.g. 'forward', 'stop', 'grab')."
                },
                "topic": {
                    "type": "string",
                    "description": f"MQTT topic. Defaults to '{MQTT_COMMAND_TOPIC}'."
                },
                "delay_after": {
                    "type": "number",
                    "description": "Seconds to pause after this command before the next. Default 0."
                }
            },
            "required": ["payload"]
        }
    },
    {
        "name": "wait_for_feedback",
        "description": (
            "Wait for the robot to send a feedback message on its status topic. "
            "Use this after a command to confirm the robot received and acted on it."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "timeout": {
                    "type": "number",
                    "description": "Seconds to wait for feedback. Default 2."
                }
            },
            "required": []
        }
    },
    {
        "name": "task_complete",
        "description": "Call this when all steps for the user's goal are finished.",
        "input_schema": {
            "type": "object",
            "properties": {
                "summary": {
                    "type": "string",
                    "description": "Brief summary of what was done."
                }
            },
            "required": ["summary"]
        }
    }
]

SYSTEM_PROMPT = """\
You are an autonomous robot task agent. The user speaks a goal and you must execute it \
by issuing a sequence of MQTT commands to the robot using the send_mqtt_command tool.

Robot capabilities (MQTT command payloads):
  Movement : forward, backward, left, right, stop
  Arm      : arm_up, arm_down, grab, release
  Utility  : ping  (robot replies with its current status)

Rules:
- Break complex goals into small, ordered steps.
- Always end movement sequences with a 'stop' command.
- Use wait_for_feedback after 'ping' or when you need to confirm robot state.
- Keep commands safe — do not issue contradictory commands simultaneously.
- When the full goal is accomplished, call task_complete with a clear summary.\
"""


class RobotAgent:
    def __init__(self):
        self.claude = anthropic.Anthropic()
        self.mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self._feedback: list[str] = []
        self._done = False

    # ------------------------------------------------------------------
    # MQTT
    # ------------------------------------------------------------------
    def _on_message(self, client, userdata, msg):
        text = msg.payload.decode()
        self._feedback.append(text)
        print(f"  [ROBOT ←] {text}")

    def connect(self):
        self.mqtt_client.on_message = self._on_message
        self.mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
        self.mqtt_client.subscribe(MQTT_FEEDBACK_TOPIC)
        self.mqtt_client.loop_start()
        print(f"[MQTT] Connected to {MQTT_BROKER}")

    def disconnect(self):
        self.mqtt_client.loop_stop()
        self.mqtt_client.disconnect()
        print("[MQTT] Disconnected.")

    # ------------------------------------------------------------------
    # Audio / STT
    # ------------------------------------------------------------------
    def listen(self) -> str:
        print("\n[LISTENING] Speak your goal...")
        recording = sd.rec(
            int(LISTEN_SECONDS * SAMPLE_RATE),
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16"
        )
        sd.wait()

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(recording.tobytes())
        buf.seek(0)

        recognizer = sr.Recognizer()
        with sr.AudioFile(buf) as source:
            audio = recognizer.record(source)
        return recognizer.recognize_google(audio)

    # ------------------------------------------------------------------
    # Tool execution
    # ------------------------------------------------------------------
    def _execute_tool(self, name: str, inputs: dict) -> str:
        if name == "send_mqtt_command":
            payload = inputs["payload"]
            topic = inputs.get("topic", MQTT_COMMAND_TOPIC)
            delay = float(inputs.get("delay_after", 0))
            self.mqtt_client.publish(topic, payload)
            print(f"  [→ MQTT] {topic}  :  {payload}")
            if delay > 0:
                time.sleep(delay)
            return f"Sent '{payload}' to '{topic}'."

        if name == "wait_for_feedback":
            timeout = float(inputs.get("timeout", 2))
            self._feedback.clear()
            time.sleep(timeout)
            if self._feedback:
                return "Robot feedback:\n" + "\n".join(self._feedback)
            return "No feedback received within timeout."

        if name == "task_complete":
            summary = inputs.get("summary", "Done.")
            print(f"\n[AGENT] Task complete: {summary}")
            self._done = True
            return "Acknowledged."

        return f"Unknown tool: {name}"

    # ------------------------------------------------------------------
    # Agent loop
    # ------------------------------------------------------------------
    def run(self, goal: str):
        print(f"\n[AGENT] Goal: {goal}")
        self._done = False
        messages = [{"role": "user", "content": goal}]

        while not self._done:
            response = self.claude.messages.create(
                model=MODEL,
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
            )

            for block in response.content:
                if block.type == "text" and block.text.strip():
                    print(f"[CLAUDE] {block.text.strip()}")

            if response.stop_reason == "end_turn":
                # Claude finished without calling task_complete — still done.
                print("[AGENT] Claude finished planning.")
                break

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        result = self._execute_tool(block.name, block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })
                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": tool_results})

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def start(self):
        print("=" * 52)
        print("   AUTONOMOUS ROBOT TASK AGENT  (say 'exit' to quit)")
        print("=" * 52)
        self.connect()

        try:
            while True:
                try:
                    goal = self.listen()
                    print(f"[STT] Heard: {goal}")

                    if any(w in goal.lower() for w in ("exit", "quit", "shutdown", "stop agent")):
                        print("[AGENT] Shutting down.")
                        break

                    self.run(goal)

                except sr.UnknownValueError:
                    print("[STT] Could not understand — please try again.")
                except sr.RequestError as e:
                    print(f"[STT] API error: {e}")
                except KeyboardInterrupt:
                    break
                except Exception as e:
                    print(f"[ERROR] {e}")
        finally:
            self.disconnect()


if __name__ == "__main__":
    RobotAgent().start()
