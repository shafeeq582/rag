"""
Image captioning using Salesforce BLIP via HuggingFace Transformers.
Converts extracted video frames into natural language descriptions.
"""

import logging
import time
from dataclasses import dataclass
from typing import List, Optional

from app.services.frame_extractor import FrameInfo
from app.utils.time_utils import seconds_to_timestamp

logger = logging.getLogger(__name__)


@dataclass
class FrameCaption:
    """A frame paired with its generated natural language caption."""
    frame_info: FrameInfo
    caption: str
    source_type: str = "image_caption"


@dataclass
class VisualChunk:
    """A visual chunk ready for embedding and storage — mirrors TranscriptChunk shape."""
    chunk_index: int
    video_id: str
    text: str           # prefixed caption: "At MM:SS, the video shows: ..."
    start_time: float
    end_time: float
    frame_path: str
    source_type: str = "image_caption"


class ImageCaptioner:
    """
    Generates natural language captions for video frames using BLIP.
    Model is cached at class level — loaded once and reused across calls.
    """

    _model = None
    _processor = None
    _device: str = "cpu"

    @classmethod
    def load_model(
        cls,
        model_name: str = "Salesforce/blip-image-captioning-base",
    ) -> None:
        """
        Load BLIP model and processor from HuggingFace.
        Caches as class variables to avoid repeated loading.

        Args:
            model_name: HuggingFace model identifier.
        """
        if cls._model is not None:
            logger.debug("Reusing cached BLIP model.")
            return

        import torch
        from transformers import BlipProcessor, BlipForConditionalGeneration

        cls._device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info(f"Loading BLIP model: {model_name} on {cls._device}")
        t0 = time.perf_counter()

        cls._processor = BlipProcessor.from_pretrained(model_name)
        cls._model = BlipForConditionalGeneration.from_pretrained(model_name).to(
            cls._device
        )
        cls._model.eval()

        elapsed = time.perf_counter() - t0
        logger.info(f"BLIP model loaded in {elapsed:.1f}s")

    def __init__(
        self,
        model_name: str = "Salesforce/blip-image-captioning-base",
        interval_seconds: int = 5,
    ):
        self.interval_seconds = interval_seconds
        self.__class__.load_model(model_name)

    def caption_frame(self, frame_path: str) -> str:
        """
        Generate a natural language caption for a single image.

        Args:
            frame_path: Absolute path to a JPEG/PNG frame.

        Returns:
            Caption string. Falls back to empty string on failure.
        """
        import torch
        from PIL import Image

        image = Image.open(frame_path).convert("RGB")
        inputs = self.__class__._processor(image, return_tensors="pt").to(
            self.__class__._device
        )

        with torch.no_grad():
            output = self.__class__._model.generate(
                **inputs,
                max_new_tokens=100,
                num_beams=4,
            )

        caption = self.__class__._processor.decode(
            output[0], skip_special_tokens=True
        ).strip()
        return caption

    def caption_batch(
        self,
        frames: List[FrameInfo],
        batch_size: int = 8,
    ) -> List[FrameCaption]:
        """
        Caption a list of frames, processing in batches for efficiency.
        Failed frames receive a fallback caption rather than crashing the pipeline.

        Args:
            frames: List of FrameInfo to caption.
            batch_size: Number of frames to process per batch (memory tuning).

        Returns:
            List of FrameCaption in the same order as input frames.
        """
        results: List[FrameCaption] = []
        total = len(frames)

        logger.info(f"Captioning {total} frames (batch_size={batch_size})")
        t0 = time.perf_counter()

        for i in range(0, total, batch_size):
            batch = frames[i : i + batch_size]
            for frame in batch:
                try:
                    caption = self.caption_frame(frame.file_path)
                except Exception as exc:
                    ts = seconds_to_timestamp(frame.timestamp_seconds)
                    caption = f"Frame at {ts}"
                    logger.warning(
                        f"Caption failed for frame {frame.frame_index} "
                        f"({frame.file_path}): {exc}"
                    )
                results.append(FrameCaption(frame_info=frame, caption=caption))

            if (i + batch_size) % 10 == 0 or (i + batch_size) >= total:
                elapsed = time.perf_counter() - t0
                logger.info(
                    f"Captioned {min(i + batch_size, total)}/{total} frames "
                    f"({elapsed:.1f}s elapsed)"
                )

        logger.info(
            f"Batch captioning complete: "
            f"{total} frames in {time.perf_counter() - t0:.1f}s"
        )
        return results

    def to_chunks(
        self,
        captions: List[FrameCaption],
        video_id: str,
    ) -> List[VisualChunk]:
        """
        Convert FrameCaption list into VisualChunk list for indexing.

        Each chunk text is prefixed with the timestamp context:
            "At MM:SS, the video shows: <caption>"

        Args:
            captions: Output of caption_batch().
            video_id: UUID string of the parent video.

        Returns:
            List of VisualChunk ready for embedding.
        """
        chunks: List[VisualChunk] = []

        for idx, fc in enumerate(captions):
            ts = seconds_to_timestamp(fc.frame_info.timestamp_seconds)
            prefixed_text = f"At {ts}, the video shows: {fc.caption}"

            end_time = fc.frame_info.timestamp_seconds + self.interval_seconds

            chunks.append(
                VisualChunk(
                    chunk_index=idx,
                    video_id=video_id,
                    text=prefixed_text,
                    start_time=fc.frame_info.timestamp_seconds,
                    end_time=end_time,
                    frame_path=fc.frame_info.file_path,
                )
            )

        logger.debug(f"Converted {len(chunks)} captions to VisualChunks for {video_id}")
        return chunks
