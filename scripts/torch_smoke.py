"""Small, offline PyTorch training, checkpoint resume, and inference check."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import torch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--steps", type=int, default=25)
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    if not 1 <= args.steps <= 500 or (args.device == "cuda" and not torch.cuda.is_available()):
        parser.error("Use 1–500 steps and an available device.")
    args.out.mkdir(parents=True, exist_ok=False)
    torch.manual_seed(42)
    x = torch.linspace(-1, 1, 128, device=args.device).reshape(-1, 1)
    y = 2 * x + 0.5
    model = torch.nn.Linear(1, 1).to(args.device)
    optimizer = torch.optim.SGD(model.parameters(), lr=0.25)
    steps = 0
    if args.resume:
        receipt = torch.load(args.resume, map_location=args.device, weights_only=True)
        model.load_state_dict(receipt["model"])
        optimizer.load_state_dict(receipt["optimizer"])
        steps = receipt["steps"]
    initial = torch.nn.functional.mse_loss(model(x), y).item()
    start = perf_counter()
    for _ in range(args.steps):
        optimizer.zero_grad()
        loss = torch.nn.functional.mse_loss(model(x), y)
        loss.backward()
        optimizer.step()
    if args.device == "cuda":
        torch.cuda.synchronize()
    elapsed = perf_counter() - start
    checkpoint = args.out / "checkpoint.pt"
    torch.save({"model": model.state_dict(), "optimizer": optimizer.state_dict(), "steps": steps + args.steps}, checkpoint)
    restored = torch.nn.Linear(1, 1).to(args.device)
    restored.load_state_dict(torch.load(checkpoint, map_location=args.device, weights_only=True)["model"])
    with torch.inference_mode():
        expected = model(x)
        inferred = restored(x)
        torch.testing.assert_close(inferred, expected)
        final = torch.nn.functional.mse_loss(inferred, y).item()
    if final > initial + 1e-8:
        raise RuntimeError("Training loss increased")
    result = {"torch": torch.__version__, "device": args.device, "steps": steps + args.steps, "seed": 42,
              "initial_mse": initial, "final_mse": final, "elapsed_seconds": elapsed, "inference_checked": True}
    if args.device == "cuda":
        result["gpu"] = torch.cuda.get_device_name()
        result["peak_allocated_bytes"] = torch.cuda.max_memory_allocated()
    (args.out / "metrics.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
