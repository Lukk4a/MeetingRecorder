import pyaudio
import wave
import numpy as np
import threading
import os
from datetime import datetime

K = 1024
CHUNK = 1024
FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 44100


class AudioRecorder:
    def __init__(self):
        self.p = pyaudio.PyAudio()
        self.is_recording = False
        self.frames_speaker = []
        self.frames_mic = []
        self.stream_speaker = None
        self.stream_mic = None
        self.speaker_device_index = None
        self.mic_device_index = None
        self._lock = threading.Lock()
        self.speaker_gain = 1.0
        self.mic_gain = 1.0
        self.speaker_level = 0.0
        self.mic_level = 0.0
        self._level_callback = None
        self._speaker_level_sum = 0.0
        self._mic_level_sum = 0.0
        self._level_count = 0

    def get_input_devices(self):
        devices = []
        for i in range(self.p.get_device_count()):
            info = self.p.get_device_info_by_index(i)
            if info['maxInputChannels'] > 0:
                devices.append((i, info['name']))
        return devices

    def find_loopback_device(self):
        for i in range(self.p.get_device_count()):
            info = self.p.get_device_info_by_index(i)
            name = info['name'].lower()
            if info['maxInputChannels'] > 0:
                if 'loopback' in name or 'stereo mix' in name or '立体声混音' in name or 'wave out' in name or 'what u hear' in name:
                    return i
        return None

    def set_level_callback(self, callback):
        self._level_callback = callback

    def _compute_level(self, data):
        if not data:
            return 0.0
        samples = np.frombuffer(data, dtype=np.int16).astype(np.float32)
        if len(samples) == 0:
            return 0.0
        rms = np.sqrt(np.mean(samples ** 2))
        level = rms / 32768.0
        return min(level, 1.0)

    def _speaker_callback(self, in_data, frame_count, time_info, status):
        with self._lock:
            self.frames_speaker.append(in_data)
        level = self._compute_level(in_data)
        self.speaker_level = level
        self._speaker_level_sum += level
        self._level_count += 1
        if self._level_callback:
            self._level_callback('speaker', level)
        return (None, pyaudio.paContinue)

    def _mic_callback(self, in_data, frame_count, time_info, status):
        with self._lock:
            self.frames_mic.append(in_data)
        level = self._compute_level(in_data)
        self.mic_level = level
        self._mic_level_sum += level
        if self._level_callback:
            self._level_callback('mic', level)
        return (None, pyaudio.paContinue)

    def start_recording(self, speaker_device_index, mic_device_index):
        if self.is_recording:
            return False

        self.speaker_device_index = speaker_device_index
        self.mic_device_index = mic_device_index
        self.frames_speaker = []
        self.frames_mic = []
        self.speaker_level = 0.0
        self.mic_level = 0.0
        self._speaker_level_sum = 0.0
        self._mic_level_sum = 0.0
        self._level_count = 0
        self.is_recording = True

        try:
            self.stream_speaker = self.p.open(
                format=FORMAT,
                channels=CHANNELS,
                rate=RATE,
                input=True,
                input_device_index=speaker_device_index,
                frames_per_buffer=CHUNK,
                stream_callback=self._speaker_callback
            )
        except Exception as e:
            print(f"Failed to open speaker stream: {e}")
            self.is_recording = False
            return False

        try:
            self.stream_mic = self.p.open(
                format=FORMAT,
                channels=CHANNELS,
                rate=RATE,
                input=True,
                input_device_index=mic_device_index,
                frames_per_buffer=CHUNK,
                stream_callback=self._mic_callback
            )
        except Exception as e:
            print(f"Failed to open mic stream: {e}")
            self.stream_speaker.stop_stream()
            self.stream_speaker.close()
            self.stream_speaker = None
            self.is_recording = False
            return False

        return True

    def stop_recording(self):
        if not self.is_recording:
            return None

        self.is_recording = False

        if self.stream_speaker:
            try:
                if self.stream_speaker.is_active():
                    self.stream_speaker.stop_stream()
                self.stream_speaker.close()
            except Exception as e:
                print(f"Error closing speaker stream: {e}")
            self.stream_speaker = None

        if self.stream_mic:
            try:
                if self.stream_mic.is_active():
                    self.stream_mic.stop_stream()
                self.stream_mic.close()
            except Exception as e:
                print(f"Error closing mic stream: {e}")
            self.stream_mic = None

        with self._lock:
            speaker_frames = list(self.frames_speaker)
            mic_frames = list(self.frames_mic)

        print(f"Recorded frames - speaker: {len(speaker_frames)}, mic: {len(mic_frames)}")
        return speaker_frames, mic_frames

    def _compute_rms(self, frames):
        if not frames:
            return 0.0
        all_data = b''.join(frames)
        samples = np.frombuffer(all_data, dtype=np.int16).astype(np.float32)
        if len(samples) == 0:
            return 0.0
        return float(np.sqrt(np.mean(samples ** 2)))

    def _apply_gain(self, frames, gain):
        if gain == 1.0:
            return frames
        result = []
        for f in frames:
            data = np.frombuffer(f, dtype=np.int16).astype(np.float32)
            data = data * gain
            data = np.clip(data, -32768, 32767).astype(np.int16)
            result.append(data.tobytes())
        return result

    def save_mixed_wav(self, filepath, frames_speaker, frames_mic):
        if not frames_speaker and not frames_mic:
            print("No frames to save")
            return False

        speaker_gain_frames = self._apply_gain(frames_speaker, self.speaker_gain)
        mic_gain_frames = self._apply_gain(frames_mic, self.mic_gain)

        spk_rms = self._compute_rms(speaker_gain_frames)
        mic_rms = self._compute_rms(mic_gain_frames)

        target_rms = max(spk_rms, mic_rms)
        if target_rms < 1.0:
            target_rms = 1.0

        spk_norm = target_rms / spk_rms if spk_rms > 0 else 1.0
        mic_norm = target_rms / mic_rms if mic_rms > 0 else 1.0

        spk_norm = min(spk_norm, 10.0)
        mic_norm = min(mic_norm, 10.0)

        print(f"RMS - speaker: {spk_rms:.0f}, mic: {mic_rms:.0f}")
        print(f"Normalize gain - speaker: {spk_norm:.2f}x, mic: {mic_norm:.2f}x")

        max_len = max(len(speaker_gain_frames), len(mic_gain_frames))

        mixed_frames = []
        for i in range(max_len):
            if i < len(speaker_gain_frames) and i < len(mic_gain_frames):
                spk_data = np.frombuffer(speaker_gain_frames[i], dtype=np.int16).astype(np.float32)
                mic_data = np.frombuffer(mic_gain_frames[i], dtype=np.int16).astype(np.float32)
                mixed = spk_data * spk_norm * 0.5 + mic_data * mic_norm * 0.5
                mixed = np.clip(mixed, -32768, 32767).astype(np.int16)
                mixed_frames.append(mixed.tobytes())
            elif i < len(speaker_gain_frames):
                spk_data = np.frombuffer(speaker_gain_frames[i], dtype=np.int16).astype(np.float32)
                mixed = (spk_data * spk_norm * 0.5).astype(np.int16)
                mixed_frames.append(mixed.tobytes())
            else:
                mic_data = np.frombuffer(mic_gain_frames[i], dtype=np.int16).astype(np.float32)
                mixed = (mic_data * mic_norm * 0.5).astype(np.int16)
                mixed_frames.append(mixed.tobytes())

        try:
            wf = wave.open(filepath, 'wb')
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(self.p.get_sample_size(FORMAT))
            wf.setframerate(RATE)
            wf.writeframes(b''.join(mixed_frames))
            wf.close()
            print(f"Mixed WAV saved: {filepath}, size: {os.path.getsize(filepath)} bytes")
            return True
        except Exception as e:
            print(f"Mixed WAV save error: {e}")
            return False

    def save_mixed_mp3(self, filepath, frames_speaker, frames_mic):
        import tempfile
        temp_wav = os.path.join(tempfile.gettempdir(), f"_temp_mix_{datetime.now().strftime('%Y%m%d%H%M%S%f')}.wav")
        try:
            if not self.save_mixed_wav(temp_wav, frames_speaker, frames_mic):
                return False
            return self._wav_to_mp3(temp_wav, filepath)
        finally:
            if os.path.exists(temp_wav):
                os.remove(temp_wav)

    def _find_ffmpeg(self):
        import subprocess
        import sys

        if getattr(sys, 'frozen', False):
            base = sys._MEIPASS
        else:
            base = os.path.dirname(sys.executable)

        ffmpeg_paths = [
            os.path.join(base, 'ffmpeg.exe'),
            os.path.join(base, 'Scripts', 'ffmpeg.exe'),
            os.path.join(os.path.dirname(sys.executable), 'Scripts', 'ffmpeg.exe'),
            os.path.join(os.path.dirname(sys.executable), 'ffmpeg.exe'),
        ]
        for p in ffmpeg_paths:
            if os.path.exists(p):
                return p

        try:
            result = subprocess.run(['where', 'ffmpeg'], capture_output=True, text=True)
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip().split('\n')[0].strip()
        except Exception:
            pass

        return 'ffmpeg'

    def _wav_to_mp3(self, wav_path, mp3_path):
        import subprocess
        ffmpeg_path = self._find_ffmpeg()
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                import pydub.utils
                pydub.utils.FFMPEG_PATH = ffmpeg_path
                from pydub import AudioSegment
                AudioSegment.converter = ffmpeg_path
            audio = AudioSegment.from_wav(wav_path)
            audio.export(mp3_path, format="mp3", bitrate="192k")
        except Exception as e1:
            print(f"pydub export failed: {e1}, trying direct ffmpeg...")
            result = subprocess.run(
                [ffmpeg_path, '-y', '-i', wav_path, '-b:a', '192k', mp3_path],
                capture_output=True, text=True
            )
            if result.returncode != 0:
                raise RuntimeError(f"ffmpeg error: {result.stderr}")

        if not os.path.exists(mp3_path) or os.path.getsize(mp3_path) == 0:
            raise RuntimeError("MP3 file is empty or not created")

        print(f"MP3 saved: {mp3_path}, size: {os.path.getsize(mp3_path)} bytes")
        return True

    def close(self):
        self.stop_recording()
        self.p.terminate()
