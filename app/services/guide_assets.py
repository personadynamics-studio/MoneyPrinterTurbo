"""Fetch agent-selected public images into the episode's own asset directory."""

import ipaddress
import os
from pathlib import Path
import socket
import tempfile
from urllib.parse import urlsplit

import requests
from PIL import Image

from app.models.guide import GuideEpisode
from app.utils.file_security import resolve_path_within_directory


def episode_file(root: Path, value: str, *, require_file: bool = True) -> Path:
    return Path(resolve_path_within_directory(str(root), value, require_file=require_file))


def _public_image_url(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("image downloads require a public HTTPS URL without credentials")
    addresses = socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ValueError("image downloads cannot target local or reserved addresses")


def prepare_assets(episode: GuideEpisode, root: Path) -> dict[str, Path]:
    assets = {}
    for asset in episode.assets:
        target = episode_file(root, asset.path, require_file=False)
        if not target.is_file():
            if not asset.download_url:
                raise ValueError(f"{asset.asset_id}: missing image and download URL")
            _public_image_url(asset.download_url)
            target.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temporary = tempfile.mkstemp(prefix=".download-", dir=target.parent)
            try:
                with os.fdopen(descriptor, "wb") as output:
                    with requests.get(
                        asset.download_url, stream=True, timeout=(10, 60), allow_redirects=False
                    ) as response:
                        response.raise_for_status()
                        if response.is_redirect:
                            raise ValueError(f"{asset.asset_id}: use the final public image URL")
                        for block in response.iter_content(64 * 1024):
                            output.write(block)
                with Image.open(temporary) as image:
                    image.load()
                os.replace(temporary, target)
            except requests.RequestException as error:
                status = getattr(error.response, "status_code", "unavailable")
                raise ValueError(f"{asset.asset_id}: {type(error).__name__} (HTTP {status})") from None
            finally:
                Path(temporary).unlink(missing_ok=True)
        with Image.open(target) as image:
            image.load()
        assets[asset.asset_id] = target
    return assets
