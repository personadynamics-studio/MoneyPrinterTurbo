"""Agent-prepared guide pages -> existing TTS/subtitles -> local video project."""

import json
from fractions import Fraction
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from app.models.guide import GuideEpisode
from app.services.guide_assets import episode_file, prepare_assets
from app.services.guide_layout import HEIGHT, WIDTH, render_page


def _save_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".write-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(value, output, ensure_ascii=False, indent=2, allow_nan=False)
            output.write("\n")
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _subtitle_time(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"


def _rendered_duration(path: str) -> float:
    # Use the assembled scene's frame count, not a rounded MP3/container duration.
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=nb_frames,r_frame_rate", "-of", "json", path],
        check=True, capture_output=True, text=True, timeout=60,
    )
    stream = json.loads(result.stdout)["streams"][0]
    return float(int(stream["nb_frames"]) / Fraction(stream["r_frame_rate"]))


def build_guide(manifest: Path, output: Path, *, stage: str = "video", refresh_audio: bool = False) -> dict:
    manifest = manifest.resolve()
    root = manifest.parent
    episode = GuideEpisode.load(manifest)
    episode_file(root, episode.source_guide)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / "guide-result.json"
    previous = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    if previous.get("project_id", episode.project_id) != episode.project_id:
        raise ValueError("this output directory belongs to a different guide project")
    report = {
        "project_id": episode.project_id,
        "title": episode.title,
        "state": "assets",
        "pages": dict(previous.get("pages", {})),
    }
    current_scene = ""
    try:
        _save_json(report_path, report)
        assets = prepare_assets(episode, root)
        public_sources = {
            "guide": episode.source_guide,
            "scenes": [{"scene_id": scene.scene_id, "sources": scene.source_urls} for scene in episode.scenes],
            "assets": [asset.model_dump(exclude={"download_url"}) for asset in episode.assets],
        }
        _save_json(output / "sources.json", public_sources)
        if stage == "assets":
            report["state"] = "assets_ready"
            _save_json(report_path, report)
            return report

        report["state"] = "slides"
        for index, scene in enumerate(episode.scenes):
            current_scene = scene.scene_id
            render_page(episode, scene, assets, output / "slides" / f"{scene.scene_id}.png", index)
        shutil.copy2(output / "slides" / f"{episode.scenes[0].scene_id}.png", output / "cover.png")
        if stage == "slides":
            report["state"] = "slides_ready"
            _save_json(report_path, report)
            return report

        from moviepy import ImageClip

        from app.config import config
        from app.models.schema import VideoParams
        from app.services import task, video, voice
        from app.services.video_project import VideoProject
        from app.utils import utils
        from app.utils.subtitle_reader import moviepy_subtitles

        project_scenes = []
        for index, scene in enumerate(episode.scenes):
            current_scene = scene.scene_id
            page = output / "pages" / scene.scene_id
            page.mkdir(parents=True, exist_ok=True)
            audio_file, subtitle_file, clip_file = page / "audio.mp3", page / "subtitles.srt", page / "scene.mp4"
            old_page = previous.get("pages", {}).get(scene.scene_id, {})
            audio_request = {
                "narration": scene.narration,
                "voice_name": episode.settings.voice_name,
                "voice_rate": episode.settings.voice_rate,
                "subtitle_provider": config.app.get("subtitle_provider", "edge"),
            }
            page_request = {
                "scene": scene.model_dump(mode="json"),
                "audio": audio_request,
                "font": episode.settings.font_name,
                "heading_font": episode.settings.heading_font_name,
                "subtitle_size": episode.settings.subtitle_font_size,
                "page_number": index,
                "page_count": len(episode.scenes),
                "date": episode.date,
                "episode_title": episode.title,
                "images": {
                    asset_id: {
                        "file": [assets[asset_id].stat().st_size, assets[asset_id].stat().st_mtime_ns],
                        "label": next(asset.name for asset in episode.assets if asset.asset_id == asset_id),
                        "card_number": next(asset.card_number for asset in episode.assets if asset.asset_id == asset_id),
                    }
                    for asset_id in scene.asset_ids
                },
            }
            params = VideoParams(
                video_subject=episode.title,
                video_script=scene.narration,
                video_source="local",
                video_aspect="16:9",
                voice_name=episode.settings.voice_name,
                voice_rate=episode.settings.voice_rate,
                voice_volume=1.0,
                font_name=episode.settings.font_name,
                font_size=episode.settings.subtitle_font_size,
                subtitle_enabled=True,
                subtitle_display_mode="sentence",
                subtitle_animation="none",
                subtitle_position="bottom",
                bgm_type="",
                bgm_volume=0,
            )
            report.update(state="audio", scene_id=scene.scene_id)
            _save_json(report_path, report)
            reuse_audio = (
                not refresh_audio and old_page.get("audio_request") == audio_request
                and audio_file.is_file() and subtitle_file.is_file()
            )
            if not reuse_audio:
                task_id = f"guide-{episode.project_id}-{scene.scene_id}"
                generated_audio, _duration, sub_maker = task.generate_audio(task_id, params, scene.narration)
                if not generated_audio:
                    raise RuntimeError("the selected TTS provider did not produce this page's audio")
                generated_subtitle = task.generate_subtitle(task_id, params, scene.narration, sub_maker, generated_audio)
                if not generated_subtitle:
                    raise RuntimeError("this page has audio but no subtitles; the guide has not completed")
                shutil.copy2(generated_audio, audio_file)
                shutil.copy2(generated_subtitle, subtitle_file)
            # Keep completed audio reusable after a later render failure, but never
            # leave the old clip's request attached to newly generated audio.
            report["pages"][scene.scene_id] = {"audio_request": audio_request}
            _save_json(report_path, report)
            audio_duration = voice.get_audio_duration(str(audio_file))
            if not math.isfinite(audio_duration) or audio_duration <= 0:
                raise RuntimeError("this page has no readable audio duration")
            # The local project rounds PCM samples to the next 30-fps frame too.
            frame_count = math.ceil(round(audio_duration * 48_000) * 30 / 48_000)
            duration = frame_count / 30
            reused_clip = reuse_audio and old_page.get("request") == page_request and clip_file.is_file()
            if not reused_clip:
                report["state"] = "rendering_page"
                _save_json(report_path, report)
                with tempfile.TemporaryDirectory(prefix=".page-", dir=page) as temporary:
                    silent = Path(temporary) / "slide.mp4"
                    with ImageClip(str(output / "slides" / f"{scene.scene_id}.png")).with_duration(duration) as still:
                        still.write_videofile(str(silent), fps=30, codec="libx264", audio=False, logger=None)
                    video.generate_video(str(silent), str(audio_file), str(subtitle_file), str(clip_file), params,
                                         bgm_file_override="")
            cues = moviepy_subtitles(str(subtitle_file))
            if not cues:
                raise RuntimeError("this page's subtitle file has no usable cues")
            report["pages"][scene.scene_id] = {
                "request": page_request,
                "audio_request": audio_request,
                "audio": str(audio_file),
                "subtitles": str(subtitle_file),
                "clip": str(clip_file),
                "duration": duration,
                "reused_audio": reuse_audio,
                "reused_clip": reused_clip,
            }
            _save_json(report_path, report)
            project_scenes.append({"id": scene.scene_id, "footage": str(clip_file),
                                   "audio": str(audio_file), "narration": scene.narration})

        current_scene = ""
        report.update(state="assembling", scene_id="")
        _save_json(report_path, report)
        project_request = {
            "project_id": episode.project_id,
            "settings": {"width": WIDTH, "height": HEIGHT, "fps": 30,
                         "narration_volume": episode.settings.voice_volume,
                         "bgm_volume": episode.settings.bgm_volume},
            "scenes": project_scenes,
        }
        if episode.settings.bgm_file:
            project_request["bgm"] = str(episode_file(root, episode.settings.bgm_file))
        project = VideoProject(output / "project")
        revision = project.create_revision(project_request, relative_to=root)
        result = project.render(revision["revision_id"], ffmpeg=utils.get_ffmpeg_binary())
        report["state"] = "subtitle_timing"
        _save_json(report_path, report)
        combined_cues = []
        offset = 0.0
        for scene, rendered in zip(episode.scenes, result["scene_clips"], strict=True):
            current_scene = scene.scene_id
            duration = _rendered_duration(rendered["path"])
            for (start, end), text in moviepy_subtitles(str(output / "pages" / scene.scene_id / "subtitles.srt")):
                if start < 0 or end <= start or start >= duration:
                    raise RuntimeError(f"{scene.scene_id}: subtitle timing is outside the rendered scene")
                combined_cues.append((offset + start, offset + min(end, duration), text))
            report["pages"][scene.scene_id]["duration"] = duration
            offset += duration
        current_scene = ""
        report["state"] = "exporting"
        _save_json(report_path, report)
        export_path = Path(result["export"]["path"])
        final_path = output / "final.mp4"
        with tempfile.NamedTemporaryFile(prefix=".export-", suffix=".mp4", dir=output, delete=False) as temporary:
            staged_export = Path(temporary.name)
        try:
            shutil.copyfile(export_path, staged_export)
            os.replace(staged_export, final_path)
        finally:
            staged_export.unlink(missing_ok=True)
        subtitle_path = output / "subtitles.srt"
        subtitle_path.write_text("\n\n".join(
            f"{number}\n{_subtitle_time(start)} --> {_subtitle_time(end)}\n{text}"
            for number, (start, end, text) in enumerate(combined_cues, 1)
        ) + "\n", encoding="utf-8")
        report.update(state="complete", video=str(final_path), subtitles=str(subtitle_path),
                      revision=revision["revision_id"], duration=offset)
        report.pop("scene_id", None)
        _save_json(report_path, report)
        return report
    except BaseException as error:
        report.update(failed_stage=report.get("state"),
                      state="cancelled" if isinstance(error, KeyboardInterrupt) else "failed",
                      scene_id=current_scene, error=str(error))
        _save_json(report_path, report)
        raise
