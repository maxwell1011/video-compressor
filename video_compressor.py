import os
import subprocess
import json

def get_video_info(video_path):
    """Get video information using ffprobe"""
    try:
        cmd = [
            'ffprobe', '-v', 'quiet', '-print_format', 'json', '-show_format',
            '-show_streams', video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return json.loads(result.stdout)
    except subprocess.CalledProcessError:
        return None
    except FileNotFoundError:
        print("Error: ffmpeg/ffprobe not found. Please install ffmpeg first.")
        return None

def get_video_duration(video_info):
    """Extract video duration from video info"""
    if video_info and 'format' in video_info:
        return float(video_info['format'].get('duration', 0))
    return 0

def get_video_dimensions(video_info):
    """Extract video dimensions from video info"""
    if video_info and 'streams' in video_info:
        for stream in video_info['streams']:
            if stream.get('codec_type') == 'video':
                width = stream.get('width', 0)
                height = stream.get('height', 0)
                return width, height
    return 0, 0

def calculate_bitrate(target_size_mb, duration_seconds):
    """Calculate target bitrate based on desired file size"""
    if duration_seconds <= 0:
        return 1000  # Default bitrate
    target_bits = target_size_mb * 8 * 1024 * 1024 * 0.9
    bitrate_kbps = int(target_bits / duration_seconds / 1000)
    return max(500, min(bitrate_kbps, 10000))

def compress_videos(target_size_mb=50, max_width=1920, max_height=1080, crf_start=23):
    output_folder = "compressed_videos"
    os.makedirs(output_folder, exist_ok=True)
    supported_formats = (".mp4", ".avi", ".mov", ".mkv", ".m4v", ".wmv", ".flv", ".webm")
    video_files = [file for file in os.listdir() if file.lower().endswith(supported_formats)]

    if not video_files:
        print("No videos found in the current directory.")
        return

    for video_file in video_files:
        try:
            print(f"\nProcessing: {video_file}")
            video_info = get_video_info(video_file)
            if not video_info:
                print(f"Failed to get info for {video_file}")
                continue
            duration = get_video_duration(video_info)
            original_width, original_height = get_video_dimensions(video_info)
            print(f"Original: {original_width}x{original_height}, Duration: {duration:.1f}s")

            scale_filter = ""
            if original_width > max_width or original_height > max_height:
                scale_filter = f"-vf scale={max_width}:{max_height}:force_original_aspect_ratio=decrease"
                print(f"Will resize to fit within {max_width}x{max_height}")

            output_name = os.path.splitext(video_file)[0] + "_compressed.mp4"
            output_path = os.path.join(output_folder, output_name)

            crf = crf_start
            max_attempts = 5
            attempt = 0

            while attempt < max_attempts:
                attempt += 1
                temp_output = f"temp_{output_name}"

                cmd = [
                    'ffmpeg', '-y', '-i', video_file,
                    '-c:v', 'libx264',
                    '-crf', str(crf),
                    '-preset', 'medium',
                    '-c:a', 'aac',
                    '-b:a', '128k'
                ]

                if scale_filter:
                    cmd.extend(scale_filter.split())

                cmd.append(temp_output)

                print(f"Attempt {attempt}: CRF={crf}")

                try:
                    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
                    if os.path.exists(temp_output):
                        file_size_mb = os.path.getsize(temp_output) / (1024 * 1024)
                        print(f"Result: {file_size_mb:.2f} MB")

                        if file_size_mb <= target_size_mb or crf >= 35:
                            os.rename(temp_output, output_path)
                            print(f"✓ Compressed: {video_file} -> {output_path} ({file_size_mb:.2f} MB)")
                            break
                        else:
                            os.remove(temp_output)
                            crf += 3
                            print(f"File too large, trying CRF={crf}")
                except subprocess.CalledProcessError as e:
                    print(f"FFmpeg error: {e}")
                    if os.path.exists(temp_output):
                        os.remove(temp_output)
                    break
            else:
                print(f"Failed to compress {video_file} to target size after {max_attempts} attempts")

        except Exception as e:
            print(f"Failed to compress {video_file}: {e}")

def compress_videos_two_pass(target_size_mb=50, max_width=1920, max_height=1080):
    output_folder = "compressed_videos_2pass"
    os.makedirs(output_folder, exist_ok=True)

    supported_formats = (".mp4", ".avi", ".mov", ".mkv", ".m4v", ".wmv", ".flv", ".webm")
    video_files = [file for file in os.listdir() if file.lower().endswith(supported_formats)]

    if not video_files:
        print("No videos found in the current directory.")
        return

    for video_file in video_files:
        try:
            print(f"\nProcessing with two-pass: {video_file}")
            video_info = get_video_info(video_file)
            if not video_info:
                continue

            duration = get_video_duration(video_info)
            original_width, original_height = get_video_dimensions(video_info)
            target_bitrate = calculate_bitrate(target_size_mb, duration)
            print(f"Target bitrate: {target_bitrate}k")

            output_name = os.path.splitext(video_file)[0] + "_2pass.mp4"
            output_path = os.path.join(output_folder, output_name)

            scale_filter = ""
            if original_width > max_width or original_height > max_height:
                scale_filter = f"-vf scale={max_width}:{max_height}:force_original_aspect_ratio=decrease"

            # First pass
            cmd1 = [
                'ffmpeg', '-y', '-i', video_file,
                '-c:v', 'libx264', '-b:v', f'{target_bitrate}k',
                '-pass', '1', '-preset', 'medium', '-f', 'null'
            ]
            if scale_filter:
                cmd1.extend(scale_filter.split())
            cmd1.append('NUL' if os.name == 'nt' else '/dev/null')

            # Second pass
            cmd2 = [
                'ffmpeg', '-y', '-i', video_file,
                '-c:v', 'libx264', '-b:v', f'{target_bitrate}k',
                '-pass', '2', '-preset', 'medium',
                '-c:a', 'aac', '-b:a', '128k'
            ]
            if scale_filter:
                cmd2.extend(scale_filter.split())
            cmd2.append(output_path)

            print("Running first pass...")
            subprocess.run(cmd1, capture_output=True, check=True)

            print("Running second pass...")
            subprocess.run(cmd2, capture_output=True, check=True)

            if os.path.exists(output_path):
                file_size_mb = os.path.getsize(output_path) / (1024 * 1024)
                print(f"✓ Compressed: {video_file} -> {output_path} ({file_size_mb:.2f} MB)")

            for pass_file in ['ffmpeg2pass-0.log', 'ffmpeg2pass-0.log.mbtree']:
                if os.path.exists(pass_file):
                    os.remove(pass_file)

        except Exception as e:
            print(f"Failed to compress {video_file}: {e}")

if __name__ == "__main__":
    print("Video Compression Tool")
    print("=" * 50)
    print("Make sure ffmpeg is installed and in your PATH")
    print()

    method = input("Choose method (1=CRF, 2=Two-pass): ").strip()

    if method == "2":
        target_size = float(input("Target size in MB (default 50): ") or "50")
        compress_videos_two_pass(target_size_mb=target_size)
    else:
        target_size = float(input("Target size in MB (default 50): ") or "50")
        compress_videos(target_size_mb=target_size)
