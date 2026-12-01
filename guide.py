"""Dedicated entry point for content prepared by the current Codex agent."""

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build an illustrated narrated guide from its episode JSON")
    parser.add_argument("episode", type=Path)
    parser.add_argument("--stage", choices=("assets", "slides", "video"), default="video")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--refresh-audio", action="store_true", help="Regenerate audio when changing a provider model or voice configuration")
    args = parser.parse_args()
    try:
        from app.models.guide import GuideEpisode
        from app.services.guide_video import build_guide

        episode = GuideEpisode.load(args.episode)
        output = args.output or Path(__file__).resolve().parent / "storage" / "guides" / episode.project_id
        result = build_guide(args.episode, output, stage=args.stage, refresh_audio=args.refresh_audio)
    except (OSError, ValueError, RuntimeError) as error:
        print(json.dumps({"state": "failed", "error": str(error)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
