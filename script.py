#!/usr/bin/env python33
"""
视频字幕提取与关键帧截取工具
支持：
1. 从视频中提取内嵌字幕
2. OCR识别硬编码字幕
3. 根据字幕时间戳截取关键帧
4. 将字幕排版到截图上
"""

import os
import re
import subprocess
import json
import argparse
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import textwrap


class SubtitleExtractor:
    """字幕提取器"""
    
    def __init__(self, video_path):
        self.video_path = video_path
        
    def check_embedded_subtitles(self):
        """检查视频是否有内嵌字幕轨道"""
        cmd = ['ffprobe', '-v', 'quiet', '-print_format', 'json', 
               '-show_streams', self.video_path]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True)
            data = json.loads(result.stdout)
            
            subtitle_streams = []
            for i, stream in enumerate(data.get('streams', [])):
                if stream.get('codec_type') == 'subtitle':
                    lang = stream.get('tags', {}).get('language', 'unknown')
                    codec = stream.get('codec_name', 'unknown')
                    subtitle_streams.append({
                        'index': i,
                        'language': lang,
                        'codec': codec
                    })
            
            return subtitle_streams
        except Exception as e:
            print(f"检查字幕轨道失败: {e}")
            return []
    
    def extract_embedded_subtitle(self, stream_index=0, output_file='subtitle.srt'):
        """提取内嵌字幕"""
        cmd = ['ffmpeg', '-i', self.video_path, '-map', f'0:s:{stream_index}', 
               '-y', output_file]
        
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            print(f"✅ 字幕已提取到: {output_file}")
            return output_file
        except subprocess.CalledProcessError as e:
            print(f"❌ 提取字幕失败: {e}")
            return None
    
    def ocr_subtitle(self, output_file='subtitle.srt', interval=1, 
                     subtitle_area=None):
        """
        使用OCR识别硬编码字幕
        
        Args:
            output_file: 输出字幕文件路径
            interval: 采样间隔（秒）
            subtitle_area: 字幕区域 (x, y, width, height)，如 "0:680:1920:400"
        """
        print("📝 开始OCR识别字幕...")
        print("⚠️  这需要安装 tesseract 和 pytesseract")
        print("   Mac安装: brew install tesseract")
        print("           pip install pytesseract pillow")
        
        try:
            import pytesseract
            from PIL import Image
        except ImportError:
            print("❌ 请先安装: pip install pytesseract pillow")
            return None
        
        # 创建临时目录
        temp_dir = Path('temp_frames')
        temp_dir.mkdir(exist_ok=True)
        
        # 获取视频时长
        duration = self.get_video_duration()
        if not duration:
            return None
        
        print(f"视频时长: {duration:.2f} 秒")
        
        # 测试提取第一帧
        print("🔍 测试提取视频帧...")
        test_frame = temp_dir / 'test_frame.png'
        crop_filter = f'crop={subtitle_area},' if subtitle_area else ''
        test_cmd = [
            'ffmpeg', '-ss', '10', '-i', self.video_path,
            '-vf', f'{crop_filter}scale=iw*2:ih*2',
            '-frames:v', '1', '-y', str(test_frame)
        ]
        
        test_result = subprocess.run(test_cmd, capture_output=True)
        if not test_frame.exists():
            print(f"❌ 无法从视频提取帧！")
            print(f"错误: {test_result.stderr.decode('utf-8', errors='ignore')[:300]}")
            print("\n💡 可能的原因:")
            print("   1. 视频文件损坏")
            print("   2. ffmpeg 未正确安装")
            print("   3. 视频编码格式不支持")
            return None
        else:
            print(f"✅ 测试成功，可以提取视频帧")
            test_frame.unlink()
        
        # 每隔interval秒提取一帧
        subtitles = []
        current_text = ""
        start_time = None
        
        frame_count = int(duration / interval)
        print(f"准备提取 {frame_count} 帧进行OCR识别...")
        print("")
        
        for i in range(frame_count):
            timestamp = i * interval
            frame_file = temp_dir / f'frame_{i:04d}.png'
            
            # 提取帧
            crop_filter = f'crop={subtitle_area},' if subtitle_area else ''
            cmd = [
                'ffmpeg', '-ss', str(timestamp), '-i', self.video_path,
                '-vf', f'{crop_filter}scale=iw*2:ih*2',
                '-frames:v', '1', '-y', str(frame_file)
            ]
            
            # 执行ffmpeg命令并检查是否成功
            result = subprocess.run(cmd, capture_output=True)
            
            # 检查文件是否成功创建
            if not frame_file.exists():
                if i == 0:
                    # 第一帧失败，输出详细错误信息
                    print(f"❌ 提取第一帧失败！")
                    print(f"命令: {' '.join(cmd)}")
                    print(f"错误输出: {result.stderr.decode('utf-8', errors='ignore')[:500]}")
                continue
            
            # OCR识别
            try:
                image = Image.open(frame_file)
                text = pytesseract.image_to_string(image, lang='chi_sim+eng')
                text = text.strip()
                
                # 清理文本
                text = re.sub(r'\s+', ' ', text)
                text = text.strip()
                
                if text and len(text) > 2:
                    if text != current_text:
                        if current_text and start_time is not None:
                            subtitles.append({
                                'start': start_time,
                                'end': timestamp,
                                'text': current_text
                            })
                        
                        current_text = text
                        start_time = timestamp
                        print(f"  [{self.format_time(timestamp)}] {text[:50]}")
                
            except Exception as e:
                print(f"  ⚠️  OCR识别帧 {i} 失败: {e}")
            finally:
                # 清理临时文件
                frame_file.unlink(missing_ok=True)
        
        # 保存最后一条字幕
        if current_text and start_time is not None:
            subtitles.append({
                'start': start_time,
                'end': duration,
                'text': current_text
            })
        
        # 生成SRT文件
        if subtitles:
            self.save_srt(subtitles, output_file)
            print(f"✅ 识别到 {len(subtitles)} 条字幕，已保存到: {output_file}")
            return output_file
        else:
            print("❌ 未识别到字幕")
            return None
    
    def get_video_duration(self):
        """获取视频时长"""
        cmd = ['ffprobe', '-v', 'quiet', '-print_format', 'json',
               '-show_format', self.video_path]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True)
            data = json.loads(result.stdout)
            return float(data['format']['duration'])
        except:
            return None
    
    def save_srt(self, subtitles, output_file):
        """保存为SRT格式"""
        with open(output_file, 'w', encoding='utf-8') as f:
            for i, sub in enumerate(subtitles, 1):
                start = self.format_time(sub['start'])
                end = self.format_time(sub['end'])
                f.write(f"{i}\n")
                f.write(f"{start} --> {end}\n")
                f.write(f"{sub['text']}\n\n")
    
    @staticmethod
    def format_time(seconds):
        """格式化时间为SRT格式"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


class FrameExtractor:
    """关键帧提取器"""
    
    def __init__(self, video_path, subtitle_file):
        self.video_path = video_path
        self.subtitle_file = subtitle_file
    
    def parse_srt(self):
        """解析SRT字幕文件"""
        with open(self.subtitle_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\n|\Z)'
        matches = re.findall(pattern, content, re.DOTALL)
        
        subtitles = []
        for match in matches:
            idx, start, end, text = match
            start = start.replace(',', '.')
            text = text.strip().replace('\n', ' ')
            subtitles.append((idx, start, text))
        
        return subtitles
    
    def extract_frames(self, output_dir='frames', quality=2, add_subtitle=False,
                      font_size=48, font_color='white', position='bottom',
                      bg_color='black', bg_opacity=180, font_path=None,
                      stroke_width=6, font_style='impact', shadow=True,
                      layout='overlay', text_area_height=150, text_bg_color='black',
                      corner_radius=0, image_padding=0):
        """
        根据字幕时间戳截取关键帧
        
        Args:
            output_dir: 输出目录
            quality: 截图质量 (1-31)
            add_subtitle: 是否在图片上添加字幕
            font_size: 字体大小
            font_color: 字体颜色
            position: 字幕位置 ('top', 'center', 'bottom')
            bg_color: 背景颜色
            bg_opacity: 背景透明度 (0-255)
            font_path: 自定义字体路径
            stroke_width: 描边宽度
            font_style: 字体风格 ('impact', 'source-han', 'system')
            shadow: 是否添加阴影
            layout: 布局模式 ('overlay' 叠加在图片上, 'vertical' 上下结构)
            text_area_height: 文字区域高度（仅 vertical 布局有效）
            text_bg_color: 文字区域背景颜色（仅 vertical 布局有效）
            corner_radius: 圆角半径（仅 vertical 布局有效）
            image_padding: 图片边距（仅 vertical 布局有效）
        """
        output_path = Path(output_dir)
        output_path.mkdir(exist_ok=True)
        
        subtitles = self.parse_srt()
        total = len(subtitles)
        
        print(f"\n📸 开始截取 {total} 个关键帧...")
        if add_subtitle:
            print(f"   字幕样式: {font_size}px {font_color}, 位置: {position}")
        
        for idx, timestamp, text in subtitles:
            # 清理文本作为文件名
            safe_text = re.sub(r'[^\w\s-]', '', text)[:30]
            safe_text = safe_text.strip().replace(' ', '_')
            output_file = output_path / f"{idx.zfill(4)}_{safe_text}.png"
            
            cmd = [
                'ffmpeg', '-ss', timestamp, '-i', self.video_path,
                '-frames:v', '1', '-q:v', str(quality), '-y', str(output_file)
            ]
            
            try:
                subprocess.run(cmd, capture_output=True, check=True)
                
                # 如果需要添加字幕
                if add_subtitle:
                    self.add_subtitle_to_image(
                        str(output_file), text,
                        font_size=font_size,
                        font_color=font_color,
                        position=position,
                        bg_color=bg_color,
                        bg_opacity=bg_opacity,
                        font_path=font_path,
                        stroke_width=stroke_width,
                        font_style=font_style,
                        shadow=shadow,
                        layout=layout,
                        text_area_height=text_area_height,
                        text_bg_color=text_bg_color,
                        corner_radius=corner_radius,
                        image_padding=image_padding
                    )
                
                print(f"  ✓ [{idx.zfill(4)}/{total}] {text[:40]}")
            except subprocess.CalledProcessError as e:
                print(f"  ✗ [{idx.zfill(4)}/{total}] 截取失败")
        
        print(f"\n✅ 完成！所有帧已保存到: {output_dir}")
    
    def add_subtitle_to_image(self, image_path, text, font_size=48,
                            font_color='white', position='bottom',
                            bg_color='black', bg_opacity=0,
                            font_path=None, stroke_width=6, 
                            font_style='impact', shadow=True,
                            layout='overlay', text_area_height=150,
                            text_bg_color='black', corner_radius=0,
                            image_padding=0):
        """
        在图片上添加字幕
        
        Args:
            image_path: 图片路径
            text: 字幕文本
            font_size: 字体大小
            font_color: 字体颜色
            position: 位置 ('top', 'center', 'bottom')
            bg_color: 背景色
            bg_opacity: 背景透明度
            font_path: 字体文件路径
            stroke_width: 描边宽度
            font_style: 字体风格 ('impact', 'source-han', 'system')
            shadow: 是否添加阴影
            layout: 布局模式 ('overlay' 叠加, 'vertical' 上下结构)
            text_area_height: 文字区域高度（仅 vertical 布局）
            text_bg_color: 文字区域背景色（仅 vertical 布局）
            corner_radius: 圆角半径（仅 vertical 布局）
            image_padding: 图片边距（仅 vertical 布局）
        """
        try:
            # 打开图片
            img = Image.open(image_path)
            width, height = img.size
            
            # 加载字体
            font = self.get_font(font_size, font_path, font_style)
            
            if layout == 'vertical':
                # 上下结构布局：图片在上，文字区域在下
                self._add_subtitle_vertical(
                    img, image_path, text, font, width, height,
                    font_color, text_area_height, text_bg_color, stroke_width, shadow,
                    corner_radius, image_padding
                )
            else:
                # 叠加布局：字幕直接叠加在图片上
                self._add_subtitle_overlay(
                    img, image_path, text, font, width, height,
                    font_color, position, bg_color, bg_opacity, stroke_width, shadow
                )
            
        except Exception as e:
            print(f"    ⚠️  添加字幕失败: {e}")
    
    def _add_rounded_corners(self, img, radius):
        """给图片添加圆角"""
        # 创建圆角遮罩
        mask = Image.new('L', img.size, 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle([(0, 0), img.size], radius=radius, fill=255)
        
        # 创建带透明通道的图片
        if img.mode != 'RGBA':
            img = img.convert('RGBA')
        
        # 应用遮罩
        output = Image.new('RGBA', img.size, (0, 0, 0, 0))
        output.paste(img, (0, 0))
        output.putalpha(mask)
        
        return output
    
    def _add_subtitle_vertical(self, img, image_path, text, font, width, height,
                               font_color, text_area_height, text_bg_color, 
                               stroke_width, shadow, corner_radius=0, image_padding=0):
        """
        上下结构布局：视频截图在上，台词在下
        """
        # 解析背景颜色
        if text_bg_color.startswith('#'):
            bg_rgb = tuple(int(text_bg_color[i:i+2], 16) for i in (1, 3, 5))
        else:
            color_map = {
                'black': (0, 0, 0),
                'white': (255, 255, 255),
                'red': (255, 0, 0),
                'blue': (0, 0, 255),
                'green': (0, 255, 0),
                'gray': (128, 128, 128),
                'darkgray': (30, 30, 30),
                'lightgray': (245, 245, 245),
            }
            bg_rgb = color_map.get(text_bg_color.lower(), (0, 0, 0))
        
        # 创建临时绘图对象来计算文字大小
        temp_draw = ImageDraw.Draw(img)
        max_width = int((width - image_padding * 2) * 0.9)
        wrapped_text = self.wrap_text(text, font, max_width, temp_draw)
        
        # 计算实际需要的文字区域高度
        bbox = temp_draw.multiline_textbbox((0, 0), wrapped_text, font=font)
        text_height = bbox[3] - bbox[1]
        
        # 动态调整文字区域高度，确保有足够空间
        padding = 40
        actual_text_area_height = max(text_area_height, text_height + padding * 2)
        
        # 计算新画布尺寸（包含边距）
        new_width = width + image_padding * 2
        new_height = height + actual_text_area_height + image_padding * 2
        
        # 创建新画布
        new_img = Image.new('RGB', (new_width, new_height), bg_rgb)
        
        # 处理圆角
        if corner_radius > 0:
            rounded_img = self._add_rounded_corners(img, corner_radius)
            # 粘贴带圆角的图片（需要使用 alpha 通道作为遮罩）
            new_img.paste(rounded_img, (image_padding, image_padding), rounded_img)
        else:
            new_img.paste(img, (image_padding, image_padding))
        
        # 在文字区域绘制台词
        draw = ImageDraw.Draw(new_img, 'RGBA')
        
        # 计算文本位置（在文字区域内居中）
        text_width = bbox[2] - bbox[0]
        x = (new_width - text_width) // 2
        y = height + image_padding + (actual_text_area_height - text_height) // 2
        
        # 绘制阴影（如果启用）
        if shadow:
            shadow_offset = max(3, stroke_width // 3)
            draw.multiline_text(
                (x + shadow_offset, y + shadow_offset),
                wrapped_text,
                font=font,
                fill=(0, 0, 0, 80),
                align='center'
            )
        
        # 绘制描边（上下结构使用较细的描边）
        if stroke_width > 0:
            import math
            effective_stroke = max(2, stroke_width // 2)  # 上下结构描边减半
            for angle in range(0, 360, 45):
                offset_x = int(math.cos(math.radians(angle)) * effective_stroke)
                offset_y = int(math.sin(math.radians(angle)) * effective_stroke)
                draw.multiline_text(
                    (x + offset_x, y + offset_y),
                    wrapped_text,
                    font=font,
                    fill='black',
                    align='center'
                )
        
        # 绘制主文字
        draw.multiline_text(
            (x, y),
            wrapped_text,
            font=font,
            fill=font_color,
            align='center'
        )
        
        # 保存图片
        new_img.save(image_path, quality=95)
    
    def _add_subtitle_overlay(self, img, image_path, text, font, width, height,
                              font_color, position, bg_color, bg_opacity, 
                              stroke_width, shadow):
        """
        叠加布局：字幕直接叠加在图片上
        """
        # 创建绘图对象
        draw = ImageDraw.Draw(img, 'RGBA')
        
        # 文字换行处理
        max_width = int(width * 0.9)
        wrapped_text = self.wrap_text(text, font, max_width, draw)
        
        # 计算文本区域大小
        bbox = draw.multiline_textbbox((0, 0), wrapped_text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        
        # 计算文本位置
        x = (width - text_width) // 2
        
        if position == 'top':
            y = int(height * 0.05)
        elif position == 'center':
            y = (height - text_height) // 2
        else:  # bottom
            y = int(height * 0.85) - text_height
        
        # 添加半透明背景（如果透明度大于0）
        if bg_opacity > 0:
            padding = 20
            bg_bbox = [
                x - padding,
                y - padding,
                x + text_width + padding,
                y + text_height + padding
            ]
            
            # 将背景色转换为RGBA
            if bg_color.startswith('#'):
                bg_rgb = tuple(int(bg_color[i:i+2], 16) for i in (1, 3, 5))
            else:
                color_map = {
                    'black': (0, 0, 0),
                    'white': (255, 255, 255),
                    'red': (255, 0, 0),
                    'blue': (0, 0, 255),
                    'green': (0, 255, 0),
                }
                bg_rgb = color_map.get(bg_color.lower(), (0, 0, 0))
            
            bg_rgba = bg_rgb + (bg_opacity,)
            draw.rectangle(bg_bbox, fill=bg_rgba)
        
        # 绘制阴影（如果启用）
        if shadow:
            shadow_offset = max(4, stroke_width // 2)
            draw.multiline_text(
                (x + shadow_offset, y + shadow_offset),
                wrapped_text,
                font=font,
                fill=(0, 0, 0, 100),
                align='center'
            )
        
        # 绘制描边（使用改进的算法）
        if stroke_width > 0:
            import math
            # 使用圆形描边算法，效果更平滑
            for angle in range(0, 360, 30):
                offset_x = int(math.cos(math.radians(angle)) * stroke_width)
                offset_y = int(math.sin(math.radians(angle)) * stroke_width)
                draw.multiline_text(
                    (x + offset_x, y + offset_y),
                    wrapped_text,
                    font=font,
                    fill='black',
                    align='center'
                )
            
            # 额外的中间层描边，让描边更厚实
            if stroke_width >= 4:
                for angle in range(0, 360, 45):
                    offset_x = int(math.cos(math.radians(angle)) * (stroke_width // 2))
                    offset_y = int(math.sin(math.radians(angle)) * (stroke_width // 2))
                    draw.multiline_text(
                        (x + offset_x, y + offset_y),
                        wrapped_text,
                        font=font,
                        fill='black',
                        align='center'
                    )
        
        # 绘制主文字
        draw.multiline_text(
            (x, y),
            wrapped_text,
            font=font,
            fill=font_color,
            align='center'
        )
        
        # 保存图片
        img.save(image_path, quality=95)
    
    def get_font(self, font_size, font_path=None, font_style='impact'):
        """
        获取字体
        
        Args:
            font_size: 字体大小
            font_path: 自定义字体路径
            font_style: 字体风格 ('impact', 'source-han', 'system')
        """
        # 如果指定了字体路径，优先使用
        if font_path and os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, font_size)
            except Exception as e:
                print(f"    ⚠️  加载自定义字体失败: {e}")
        
        # 根据风格选择字体
        script_dir = Path(__file__).parent
        
        if font_style == 'impact':
            # Impact 风格：经典视频字幕字体（适合英文）
            impact_paths = [
                script_dir / 'fonts/Impact.ttf',
                '/System/Library/Fonts/Supplemental/Impact.ttf',
                '/Library/Fonts/Impact.ttf',
            ]
            for path in impact_paths:
                if os.path.exists(path):
                    try:
                        return ImageFont.truetype(str(path), font_size)
                    except:
                        continue
        
        elif font_style == 'source-han':
            # 思源黑体：现代专业字幕（中英混合）
            source_han_paths = [
                script_dir / 'fonts/SourceHanSansSC-Bold.otf',
                '/System/Library/Fonts/PingFang.ttc',  # 苹方作为备选
            ]
            for path in source_han_paths:
                if os.path.exists(path):
                    try:
                        return ImageFont.truetype(str(path), font_size)
                    except:
                        continue
        
        elif font_style == 'zcklti':
            # 站酷快乐体：可爱活泼风格字体
            zcklti_paths = [
                script_dir / 'fonts/站酷快乐体.ttf',
            ]
            for path in zcklti_paths:
                if os.path.exists(path):
                    try:
                        return ImageFont.truetype(str(path), font_size)
                    except:
                        continue
        
        # 系统字体（备选方案）
        system_font_paths = [
            '/System/Library/Fonts/PingFang.ttc',  # Mac 苹方粗体
            '/System/Library/Fonts/STHeiti Medium.ttc',  # Mac 黑体中粗
            '/System/Library/Fonts/Hiragino Sans GB.ttc',  # Mac 冬青黑
            '/Library/Fonts/Arial Unicode.ttf',
        ]
        
        for path in system_font_paths:
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, font_size)
                except:
                    continue
        
        # 如果都找不到，使用默认字体
        print("    ⚠️  未找到合适字体，使用默认字体")
        return ImageFont.load_default()
    
    def wrap_text(self, text, font, max_width, draw):
        """文本换行"""
        lines = []
        words = text
        
        # 尝试一行显示所有内容
        bbox = draw.textbbox((0, 0), words, font=font)
        if bbox[2] - bbox[0] <= max_width:
            return words
        
        # 如果一行放不下，按字符分割（增加每行字符数）
        for i in range(0, len(words), 40):  # 每行最多40个字符
            line = words[i:i+40]
            bbox = draw.textbbox((0, 0), line, font=font)
            if bbox[2] - bbox[0] <= max_width:
                lines.append(line)
            else:
                # 如果还是太长，继续分割
                for j in range(0, len(line), 30):
                    lines.append(line[j:j+30])
        
        return '\n'.join(lines)


def find_video_srt_pairs(directory):
    """
    在目录中查找匹配的视频和字幕文件对
    
    Args:
        directory: 要搜索的目录路径
        
    Returns:
        list of tuples: [(video_path, srt_path), ...]
    """
    dir_path = Path(directory)
    if not dir_path.exists() or not dir_path.is_dir():
        return []
    
    # 查找所有视频和字幕文件
    video_files = list(dir_path.glob('*.mp4')) + list(dir_path.glob('*.MP4'))
    srt_files = list(dir_path.glob('*.srt')) + list(dir_path.glob('*.SRT'))
    
    pairs = []
    
    # 尝试匹配同名的视频和字幕
    for video in video_files:
        video_stem = video.stem
        # 查找同名的srt文件
        matching_srt = None
        for srt in srt_files:
            if srt.stem == video_stem:
                matching_srt = srt
                break
        
        if matching_srt:
            pairs.append((str(video), str(matching_srt)))
        elif len(srt_files) == 1 and len(video_files) == 1:
            # 如果目录只有一个视频和一个字幕，直接配对
            pairs.append((str(video), str(srt_files[0])))
    
    return pairs


def process_batch(args):
    """
    批量处理多个视频目录
    
    Args:
        args: 命令行参数
    """
    print("🚀 开始批量处理...\n")
    
    output_base = Path(args.output)
    output_base.mkdir(exist_ok=True)
    
    total_processed = 0
    total_failed = 0
    
    for video_dir in args.video:
        dir_path = Path(video_dir)
        
        if not dir_path.exists():
            print(f"⚠️  目录不存在，跳过: {video_dir}")
            total_failed += 1
            continue
        
        if not dir_path.is_dir():
            print(f"⚠️  不是目录，跳过: {video_dir}")
            total_failed += 1
            continue
        
        # 获取目录名作为输出子目录名
        dir_name = dir_path.name
        
        # 查找视频和字幕对
        pairs = find_video_srt_pairs(video_dir)
        
        if not pairs:
            print(f"⚠️  未找到匹配的视频/字幕对: {video_dir}")
            total_failed += 1
            continue
        
        print(f"\n{'='*50}")
        print(f"📁 处理目录: {video_dir}")
        print(f"   找到 {len(pairs)} 个视频/字幕对")
        
        for video_path, srt_path in pairs:
            video_name = Path(video_path).stem
            
            # 创建输出目录：output_base/dir_name/
            output_dir = output_base / dir_name
            output_dir.mkdir(exist_ok=True)
            
            print(f"\n   📽️  处理: {Path(video_path).name}")
            print(f"      字幕: {Path(srt_path).name}")
            print(f"      输出: {output_dir}/")
            
            try:
                frame_ext = FrameExtractor(video_path, srt_path)
                frame_ext.extract_frames(
                    output_dir=str(output_dir),
                    quality=args.quality,
                    add_subtitle=args.add_subtitle,
                    font_size=args.font_size,
                    font_color=args.font_color,
                    position=args.position,
                    bg_color=args.bg_color,
                    bg_opacity=args.bg_opacity,
                    font_path=args.font_path,
                    stroke_width=args.stroke_width,
                    font_style=args.font_style,
                    shadow=args.shadow,
                    layout=args.layout,
                    text_area_height=args.text_area_height,
                    text_bg_color=args.text_bg_color,
                    corner_radius=args.corner_radius,
                    image_padding=args.image_padding
                )
                total_processed += 1
            except Exception as e:
                print(f"   ❌ 处理失败: {e}")
                total_failed += 1
    
    print(f"\n{'='*50}")
    print(f"✅ 批量处理完成！")
    print(f"   成功: {total_processed} 个")
    if total_failed > 0:
        print(f"   失败: {total_failed} 个")
    print(f"   输出目录: {output_base}/")


def main():
    parser = argparse.ArgumentParser(
        description='从动画片中提取字幕并截取对应关键帧',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 1. 检查视频是否有内嵌字幕
  python3 script.py check video.mp4
  
  # 2. 提取内嵌字幕（如果有）
  python3 script.py extract video.mp4 -o subtitle.srt
  
  # 3. OCR识别硬编码字幕
  python3 script.py ocr video.mp4 -o subtitle.srt --interval 2
  
  # 4. 根据字幕截取关键帧（不添加字幕）
  python3 script.py frames video.mp4 -s subtitle.srt -o frames/
  
  # 5. 截取关键帧并添加字幕
  python3 script.py frames video.mp4 -s subtitle.srt -o frames/ --add-subtitle
  
  # 6. 使用 Impact 字体（经典视频字幕，适合英文）
  python3 script.py frames video.mp4 -s subtitle.srt -o frames/ \\
      --add-subtitle --font-style impact --font-size 70 \\
      --stroke-width 8
  
  # 7. 使用思源黑体（现代专业，适合中英混合）
  python3 script.py frames video.mp4 -s subtitle.srt -o frames/ \\
      --add-subtitle --font-style source-han --font-size 60 \\
      --stroke-width 6
  
  # 8. 一键完成（OCR + 截图 + 添加字幕）
  python3 script.py auto video.mp4 --interval 2 --add-subtitle \\
      --font-style impact
  
  # 9. 使用上下结构布局（截图在上，台词在下）
  python3 script.py frames video.mp4 -s subtitle.srt -o frames/ \\
      --add-subtitle --layout vertical --text-bg-color black \\
      --font-color white --font-size 50
  
  # 10. 上下结构 + 自定义文字区域高度
  python3 script.py frames video.mp4 -s subtitle.srt -o frames/ \\
      --add-subtitle --layout vertical --text-area-height 200 \\
      --text-bg-color darkgray --font-color yellow
  
  # 11. 批量处理多个视频目录
  python3 script.py batch video1/ video2/ video3/ -o output/
  # 每个目录下需要有 *.mp4 和 *.srt 文件，输出到 output/video1/ output/video2/ 等
        """
    )
    
    parser.add_argument('action', choices=['check', 'extract', 'ocr', 'frames', 'auto', 'batch'],
                       help='操作类型: check/extract/ocr/frames/auto 处理单个视频, batch 批量处理多个目录')
    parser.add_argument('video', nargs='+', help='视频文件路径，或批量模式下的视频目录列表')
    parser.add_argument('-s', '--subtitle', help='字幕文件路径')
    parser.add_argument('-o', '--output', default='subtitle.srt', 
                       help='输出文件/目录')
    parser.add_argument('--interval', type=float, default=1.0,
                       help='OCR采样间隔（秒），默认1秒')
    parser.add_argument('--area', help='字幕区域，格式: x:y:width:height')
    parser.add_argument('--quality', type=int, default=2,
                       help='截图质量 (1-31，越小越好)，默认2')
    
    # 字幕样式参数
    parser.add_argument('--no-add-subtitle', action='store_false', dest='add_subtitle',
                       help='不在截图上添加字幕（默认添加）')
    parser.add_argument('--font-size', type=int, default=60,
                       help='字体大小，默认60')
    parser.add_argument('--font-color', default='black',
                       help='字体颜色，默认black')
    parser.add_argument('--position', choices=['top', 'center', 'bottom'],
                       default='bottom', help='字幕位置，默认bottom')
    parser.add_argument('--bg-color', default='red',
                       help='背景颜色，默认red')
    parser.add_argument('--bg-opacity', type=int, default=0,
                       help='背景透明度 (0-255)，默认0(无背景)')
    parser.add_argument('--font-path', default='Mona-SemiBold.ttf',
                       help='自定义字体文件路径，默认Mona-SemiBold.ttf')
    parser.add_argument('--stroke-width', type=int, default=0,
                       help='描边宽度，默认0')
    parser.add_argument('--font-style', choices=['impact', 'source-han', 'system', 'zcklti'],
                       default='zcklti',
                       help='字体风格: impact(经典视频字幕), source-han(思源黑体), system(系统字体), zcklti(站酷快乐体)')
    parser.add_argument('--shadow', action='store_true',
                       help='添加阴影效果（默认不添加）')
    parser.add_argument('--layout', choices=['overlay', 'vertical'],
                       default='vertical',
                       help='布局模式: overlay(叠加在图片上), vertical(上下结构，截图在上台词在下)')
    parser.add_argument('--text-area-height', type=int, default=200,
                       help='文字区域高度(仅vertical布局有效)，默认200')
    parser.add_argument('--text-bg-color', default='lightgray',
                       help='文字区域背景色(仅vertical布局有效)，默认lightgray')
    parser.add_argument('--corner-radius', type=int, default=20,
                       help='视频截图圆角半径(仅vertical布局有效)，默认20')
    parser.add_argument('--image-padding', type=int, default=20,
                       help='视频截图边距(仅vertical布局有效)，默认20')
    
    args = parser.parse_args()
    
    # 批量处理模式
    if args.action == 'batch':
        process_batch(args)
        return
    
    # 单文件模式，使用第一个路径
    video_path = args.video[0]
    
    if not os.path.exists(video_path):
        print(f"❌ 视频文件不存在: {video_path}")
        return
    
    extractor = SubtitleExtractor(video_path)
    
    if args.action == 'check':
        print("🔍 检查视频字幕轨道...")
        streams = extractor.check_embedded_subtitles()
        if streams:
            print(f"\n✅ 找到 {len(streams)} 个内嵌字幕轨道（可直接提取）:")
            for i, stream in enumerate(streams):
                print(f"  [{i}] 语言: {stream['language']}, "
                      f"编码: {stream['codec']}")
            print("\n💡 使用以下命令提取字幕:")
            print(f"   python3 {os.path.basename(__file__)} extract {video_path} -o subtitle.srt")
        else:
            print("\n❌ 未找到内嵌字幕轨道")
            print("\n📺 这通常意味着：")
            print("   1. 字幕是硬编码的（烧在画面上）")
            print("   2. 视频本身没有字幕")
            print("\n💡 如果字幕是硬编码的，使用OCR识别:")
            print(f"   python3 {os.path.basename(__file__)} ocr {video_path}")
            print("\n💡 提示：先用 ffplay 或播放器查看视频，确认是否有字幕")
    
    elif args.action == 'extract':
        print("📤 提取内嵌字幕...")
        extractor.extract_embedded_subtitle(output_file=args.output)
    
    elif args.action == 'ocr':
        extractor.ocr_subtitle(output_file=args.output, 
                              interval=args.interval,
                              subtitle_area=args.area)
    
    elif args.action == 'frames':
        if not args.subtitle or not os.path.exists(args.subtitle):
            print("❌ 请指定字幕文件: --subtitle subtitle.srt")
            return
        
        frame_ext = FrameExtractor(video_path, args.subtitle)
        frame_ext.extract_frames(
            output_dir=args.output,
            quality=args.quality,
            add_subtitle=args.add_subtitle,
            font_size=args.font_size,
            font_color=args.font_color,
            position=args.position,
            bg_color=args.bg_color,
            bg_opacity=args.bg_opacity,
            font_path=args.font_path,
            stroke_width=args.stroke_width,
            font_style=args.font_style,
            shadow=args.shadow,
            layout=args.layout,
            text_area_height=args.text_area_height,
            text_bg_color=args.text_bg_color,
            corner_radius=args.corner_radius,
            image_padding=args.image_padding
        )
    
    elif args.action == 'auto':
        print("🚀 开始自动处理...\n")
        
        # 先检查是否有内嵌字幕
        streams = extractor.check_embedded_subtitles()
        subtitle_file = 'subtitle.srt'
        
        if streams:
            print("✅ 发现内嵌字幕，直接提取\n")
            subtitle_file = extractor.extract_embedded_subtitle()
        else:
            print("⚠️  未发现内嵌字幕，使用OCR识别\n")
            subtitle_file = extractor.ocr_subtitle(
                output_file=subtitle_file,
                interval=args.interval,
                subtitle_area=args.area
            )
        
        if subtitle_file and os.path.exists(subtitle_file):
            print("\n" + "="*50)
            frame_ext = FrameExtractor(video_path, subtitle_file)
            frame_ext.extract_frames(
                output_dir=args.output,
                quality=args.quality,
                add_subtitle=args.add_subtitle,
                font_size=args.font_size,
                font_color=args.font_color,
                position=args.position,
                bg_color=args.bg_color,
                bg_opacity=args.bg_opacity,
                font_path=args.font_path,
                stroke_width=args.stroke_width,
                font_style=args.font_style,
                shadow=args.shadow,
                layout=args.layout,
                text_area_height=args.text_area_height,
                text_bg_color=args.text_bg_color,
                corner_radius=args.corner_radius,
                image_padding=args.image_padding
            )
        else:
            print("❌ 字幕提取失败，无法继续")


if __name__ == '__main__':
    main()