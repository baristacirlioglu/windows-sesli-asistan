from __future__ import annotations


def technical_error_message(error: BaseException | str | None) -> str | None:
    if error is None:
        return None
    message = str(error).strip()
    if message:
        return message
    if isinstance(error, BaseException):
        return error.__class__.__name__
    return None


def user_facing_error_message(error: BaseException | str | None) -> str | None:
    message = technical_error_message(error)
    if not message:
        return None

    normalized = message.casefold()
    if "audio format mismatch" in normalized or "sample rate" in normalized:
        return "Audio format mismatch. Check sample rate and channel settings."
    if "channel count" in normalized or "sample width" in normalized:
        return "Audio format mismatch. Check sample rate and channel settings."
    if "microphone" in normalized or "input stream" in normalized:
        return "Microphone could not start. Check the input device."
    if "speaker" in normalized or "output stream" in normalized:
        return "Speaker could not start. Check the output device."
    if "wake word model" in normalized or "atlas_wake_word_model_path" in normalized:
        return "Wake word model is not ready. Check the model path."
    if "openwakeword" in normalized:
        return "openWakeWord is not ready. Check installation and model path."
    if "windows speech" in normalized:
        return "Windows speech wake word is not ready. Check speech setup."
    if "realtime websocket" in normalized or "transport" in normalized:
        return "Realtime connection failed. Check network and API key setup."
    return message
