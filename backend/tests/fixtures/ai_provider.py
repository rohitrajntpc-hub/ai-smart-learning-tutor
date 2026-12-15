"""Loopback provider fixture for integration tests."""

import argparse
import json
import io
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def fixture_vector(text):
    text = text.casefold()
    if any(word in text for word in ("telescope", "saturn", "galaxies")):
        return [0, 0, 1]
    if any(word in text for word in ("osmosis", "selective membrane", "परासरण")):
        return [1, 0, 0]
    return [0, 1, 0]


def fixture_quiz(request):
    keys = list(request["excerpts"])
    if not keys:
        return {"questions": []}
    questions = []
    stems = [
        "What passes through a selective membrane during osmosis?",
        "During osmosis, which substance moves across the membrane?",
        "Which substance is the moving solvent in osmosis?",
    ]
    for number in range(1, min(request["count"], len(stems)) + 1):
        question = {
            "text": stems[number - 1],
            "source_id": keys[-1],
            "explanation": "Water moves through a selective membrane during osmosis.",
        }
        if request["question_type"] == "mcq":
            question.update(options=["Salt", "Water", "Sugar", "Fiber"], correct_option=1)
        elif request["question_type"] == "true_false":
            question.update(text=f"{number}. Osmosis is movement of water through a selective membrane.",
                            correct_boolean=True)
        else:
            question.update(correct_text="Water moves through a selective membrane",
                            rubric="Identify the movement of water through a selective membrane.")
        questions.append(question)
    return {"questions": questions}


def fixture_grades(request):
    return {"grades": [
        {"id": item["id"], "correct": "semipermeable" in item["student_answer"].casefold(),
         "feedback": "The response describes movement through a semipermeable membrane."}
        for item in request["items"]
    ]}


class FixtureProvider(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/v1/audio/transcriptions":
            payload = b'{"text":"Explain osmosis."}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if self.path == "/v1/audio/speech":
            with io.BytesIO() as output:
                with wave.open(output, "wb") as wavefile:
                    wavefile.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                    wavefile.writeframes(bytes(32_000))
                payload = output.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        data = json.loads(body)
        if self.path == "/v1/embeddings":
            values = [{"index": index, "embedding": fixture_vector(text)} for index, text in enumerate(data["input"])]
            result = {"data": values}
        elif self.path == "/v1/chat/completions":
            outgoing = data["messages"][-1]["content"]
            is_vision = isinstance(outgoing, list)
            request = json.loads(outgoing[0]["text"] if is_vision else outgoing)
            if is_vision:
                answer = json.dumps({"answer": "A diagram of a selective membrane.", "source_ids": []})
            elif request.get("task") == "flashcard_generation":
                source = list(request["excerpts"])[-1]
                stems = ["What moves during osmosis?", "What is the role of the membrane?", "What does a membrane separate?"]
                answer = json.dumps({"cards": [{"front": stem, "back": "Water moves across the selective membrane.",
                                                "source_id": source} for stem in stems[:request["count"]]]})
            elif request.get("task") == "quiz_generation":
                answer = json.dumps(fixture_quiz(request), ensure_ascii=False)
            elif request.get("task") == "quiz_grading":
                answer = json.dumps(fixture_grades(request), ensure_ascii=False)
            else:
                excerpts = request["excerpts"]
                question = request["question"].casefold()
                references = list(excerpts)[:1]
                if "invalid citation" in question:
                    references = ["INVALID"]
                if "Hindi (Devanagari)" in data["messages"][0]["content"]:
                    text = "**चरण 1:** पानी एक चयनात्मक झिल्ली से गुजरता है।"
                elif references:
                    text = "**Osmosis** is the movement of water through a selective membrane."
                else:
                    text = "A telescope collects light to help you observe distant objects."
                answer = json.dumps({"answer": text, "source_ids": references}, ensure_ascii=False)
            result = {"choices": [{"message": {"content": answer}, "finish_reason": "stop"}],
                      "usage": {"prompt_tokens": 12, "completion_tokens": 21}}
        else:
            self.send_error(404)
            return
        body = json.dumps(result, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=58132)
    options = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", options.port), FixtureProvider) as server:
        print(f"Test AI provider ready at http://127.0.0.1:{options.port}/v1", flush=True)
        server.serve_forever()
