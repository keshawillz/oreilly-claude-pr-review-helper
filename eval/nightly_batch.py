"""Nightly test suggestions through the Message Batches API.

Nobody is waiting for this job, so it takes the 50 percent batch discount.

    python eval/nightly_batch.py                      # submit tonight's batch
    python eval/nightly_batch.py --results BATCH_ID   # read it tomorrow morning
"""
import sys
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent.parent
client = anthropic.Anthropic()


def submit(changed_modules):
    requests = []
    for path in changed_modules:
        source = (ROOT / "sample_app" / path).read_text()
        prompt = "Suggest missing tests for this module:\n\n" + source
        requests.append({
            "custom_id": path.replace("/", "-").replace(".", "-"),
            "params": {
                "model": "claude-sonnet-5",
                "max_tokens": 4096,
                "messages": [{"role": "user", "content": prompt}],
            },
        })
    batch = client.messages.batches.create(requests=requests)
    print("submitted:", batch.id, batch.processing_status)
    return batch


def show_results(batch_id):
    batch = client.messages.batches.retrieve(batch_id)
    if batch.processing_status != "ended":
        print("not finished yet:", batch.processing_status)
        return
    for entry in client.messages.batches.results(batch_id):
        print("=====", entry.custom_id, entry.result.type)
        if entry.result.type == "succeeded":
            for block in entry.result.message.content:
                if block.type == "text":            # skip thinking blocks
                    print(block.text)


if __name__ == "__main__":
    if "--results" in sys.argv:
        show_results(sys.argv[sys.argv.index("--results") + 1])
    else:
        submit(["app/pricing.py", "app/orders.py", "app/auth.py"])
