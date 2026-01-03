import os
from datetime import timedelta
from typing import List, Tuple, Union, Iterator
import re


class Subtitle:
    """
        A class to represent a single subtitle unit in a subtitle file.

        Attributes
        ----------
        start : timedelta
            The start time of the subtitle.
        end : timedelta
            The end time of the subtitle.
        text : str
            The text content of the subtitle.

        Methods
        -------
        _print_duration(duration: timedelta) -> str:
            Returns a formatted string representing the given duration.
        __str__() -> str:
            Returns a string representation of the subtitle, including start and end times and text content.
        __repr__() -> str:
            Returns a string representation of the Subtitle object with its attributes.
    """

    def __init__(self, start_duration, end_duration, text):
        self.start = start_duration
        self.end = end_duration
        self.text = text.strip()

    @staticmethod
    def _print_duration(duration):
        hours, remainder = divmod(duration.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{duration.microseconds // 1000:03d}"

    def __str__(self):
        return f"{self._print_duration(self.start)} --> {self._print_duration(self.end)}\n{self.text}\n\n"

    def __repr__(self):
        return f"Subtitle Object start:{self.start}, end:{self.end}, text:'{self.text}'"


class SimpleSrt:
    """
        A class to parse and manipulate Simple SubRip (SRT) subtitle files.

        Attributes
        ----------
        subs : List[Subtitle]
            A list of Subtitle objects representing the parsed subtitles in the input SRT string.

        Methods
        -------
        get_duration(parts: Tuple[int, int, int, int]) -> timedelta:
        Returns a timedelta object representing the duration from a tuple of hours, minutes, seconds, and milliseconds.

        parse_timecode_string(line: str) -> Union[bool, Tuple[timedelta, timedelta]]:
            Parses a timecode string from an SRT file and returns a tuple of start and end timedelta objects.
            If the line does not contain a valid timecode, returns False.

        parse_srt(subtitle_text: str) -> List[Subtitle]:
            Parses the input SRT string and returns a list of Subtitle objects.

        Usage
        -----
        srt = SimpleSrt(srt_string)
        subs = srt.subs
        """

    def __init__(self, srt_string):
        self.subs = self.parse_srt(srt_string)

    @staticmethod
    def get_duration(parts):
        """
        get_duration(parts: Tuple[int, int, int, int]) -> timedelta:
        Returns a timedelta object representing the duration from a tuple of hours, minutes, seconds, and milliseconds.

        :param parts:  Tuple[int, int, int, int])
        :return: timedelta
        """
        hour, minute, second, millisecond = parts

        return timedelta(hours=hour, minutes=minute, seconds=second, milliseconds=millisecond)

    def parse_timecode_string(self, line) -> Union[bool, Tuple[timedelta, timedelta]]:
        """
        Parses a timecode string from an SRT file and returns a tuple of start and end timedelta objects.
        If the line does not contain a valid timecode, returns False.

        :param line: string of srt timecode hh:mm:ss,mss --> hh:mm:ss,mss
        :return: tuple of timedelta objects of start and end time
        """
        time_frame_pattern = re.compile(r"(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)")

        if "-->" in line:
            timing = time_frame_pattern.match(line.strip())
            if timing is None:
                return False

            start = self.get_duration([int(x) for x in timing.groups()[0:4]])
            end = self.get_duration([int(x) for x in timing.groups()[4:8]])
            return start, end
        return False

    def parse_srt(self, subtitle_text):
        srtlines = [x for x in subtitle_text.split("\n") if len(x.strip()) > 0]
        srtlines += ["", ""]

        i = 0
        while i < len(srtlines):
            timecode = self.parse_timecode_string(srtlines[i])
            if timecode:
                y = 0
                text = ""
                try:
                    while not self.parse_timecode_string(srtlines[y + i + 2]):
                        text += srtlines[y + i + 1] + "\n"
                        y += 1
                except IndexError:
                    pass
                start, end = timecode
                yield Subtitle(start, end, text)
                i += y + 1
            else:
                i += 1


def dedupe_yt_srt(subs_iter):
    previous_subtitle = None
    index = 1
    text = ""
    for subtitle in subs_iter:

        if previous_subtitle is None:  # first interation set previous subtitle for comparison
            previous_subtitle = subtitle
            continue

        subtitle.text = subtitle.text.strip()  # remove trailing linebreaks

        if len(subtitle.text) == 0:  # skip over empty subtitles
            continue

        if (subtitle.start - subtitle.end < timedelta(milliseconds=150) and  # very short
                subtitle.text in previous_subtitle.text):  # same text as previous
            previous_subtitle.end = subtitle.end  # lengthen previous subtitle
            continue

        # 检查是否当前字幕的内容已经完全包含在前一个字幕的末尾
        prev_text = previous_subtitle.text.strip()
        curr_text = subtitle.text.strip()
        
        # 如果当前字幕的前N个词已经在前一个字幕的末尾出现，说明是重复
        curr_words = curr_text.split()
        prev_words = prev_text.split()
        
        # 检查重叠词数（最多检查前10个词）
        max_overlap_check = min(10, len(curr_words), len(prev_words))
        overlap_count = 0
        
        for i in range(1, max_overlap_check + 1):
            # 检查当前字幕的前i个词是否与前一个字幕的后i个词匹配
            if curr_words[:i] == prev_words[-i:]:
                overlap_count = i
        
        # 如果有重叠，移除重复部分
        if overlap_count > 0:
            # 移除当前字幕中重复的开头部分
            subtitle.text = ' '.join(curr_words[overlap_count:])
            if len(subtitle.text.strip()) == 0:
                # 完全重复，跳过
                previous_subtitle.end = subtitle.end
                continue

        current_lines = subtitle.text.split("\n")
        last_lines = previous_subtitle.text.split("\n")

        singleword = False

        if len(current_lines) > 0 and len(last_lines) > 0 and current_lines[0] == last_lines[-1]:  # if first current is  last previous
            if len(last_lines) == 1:
                if len(last_lines[0].split(" ")) < 2 and len(last_lines[0]) > 2:  # if  is just one word
                    singleword = True
                    subtitle.text = current_lines[0] + " " + "\n".join(current_lines[1:])  # remove line break after single word

                else:
                    subtitle.text = "\n".join(current_lines[1:])  # discard first line of current
            else:
                subtitle.text = "\n".join(current_lines[1:])  # discard first line of current
        else:  # not fusing two lines
            if len(subtitle.text.split(" ")) <= 2:  # only one word in subtitle

                previous_subtitle.end = subtitle.end  # lengthen previous subtitle
                title_text = subtitle.text
                if title_text[0] != " ":
                    title_text = " " + title_text

                previous_subtitle.text += title_text  # add text to previous
                continue  # drop this subtitle

        if subtitle.start <= previous_subtitle.end:  # remove overlap and let 1ms gap
            previous_subtitle.end = subtitle.start - timedelta(milliseconds=1)

        if subtitle.start >= subtitle.end:  # swap start and end if wrong order
            end = subtitle.end
            subtitle.end = subtitle.start
            subtitle.start = end

        if not singleword:
            yield previous_subtitle
        previous_subtitle = subtitle
        index += 1
    yield previous_subtitle


def subs_to_text(subs_iter):
    index = 1
    text = ""

    for subtitle in subs_iter:
        text += f"{index}\n{subtitle}"  # conversion to str handles adding timecode
        index += 1

    return text


def remove_sound_effects(subs_iter):
    """
    Remove common sound effect labels like [Music], [Applause], etc.
    Also removes subtitles that only contain such labels.
    """
    sound_effects = [
        r'\[music\]', r'\[applause\]', r'\[laughter\]', r'\[cheering\]',
        r'\[music\]', r'\[applause\]', r'\[laughter\]', r'\[cheering\]',
        r'\[audio\]', r'\[sound\]', r'\[noise\]', r'\[background\]',
        r'\[music\]', r'\[applause\]', r'\[laughter\]', r'\[cheering\]',
        r'\(music\)', r'\(applause\)', r'\(laughter\)', r'\(cheering\)',
        r'\[♪\]', r'\[♫\]', r'\[music\]', r'\[applause\]',
        r'^\[.*?\]$', r'^\(.*?\)$'  # Any content in brackets/parentheses on its own
    ]

    # Combine all patterns into one regex
    combined_pattern = '|'.join(sound_effects)
    remove_pattern = re.compile(combined_pattern, re.IGNORECASE)

    for subtitle in subs_iter:
        original_text = subtitle.text.strip()

        if len(original_text) == 0:
            continue

        # Remove all sound effect labels
        cleaned_text = remove_pattern.sub('', original_text)

        # Clean up extra whitespace
        cleaned_text = ' '.join(cleaned_text.split())

        # Only keep subtitle if it has actual content left
        if len(cleaned_text) > 0:
            subtitle.text = cleaned_text
            yield subtitle


def split_at_last_complete_sentence(text):
    """
    在最后一个完整句子处分割文本。
    返回：(完整部分, 不完整部分)
    如果全部完整，返回 (text, '')
    如果全部不完整，返回 ('', text)
    """
    sentence_endings = ('.', '!', '?', '。', '！', '？')
    
    # 找到所有句子结束符的位置
    last_complete_pos = -1
    for i in range(len(text) - 1, -1, -1):
        if text[i] in sentence_endings:
            # 找到了句子结束符，检查后面是否还有实质内容
            remaining = text[i+1:].strip()
            if remaining:
                # 后面还有内容，这是分割点
                last_complete_pos = i
                break
            else:
                # 后面没内容了，整个文本都是完整的
                return (text, '')
    
    if last_complete_pos == -1:
        # 没有找到句子结束符，整个文本都不完整
        return ('', text)
    
    # 在最后一个完整句子处分割
    complete_part = text[:last_complete_pos + 1].strip()
    incomplete_part = text[last_complete_pos + 1:].strip()
    
    return (complete_part, incomplete_part)


def is_sentence_incomplete(text):
    """
    判断一个句子片段是否看起来不完整（仅根据标点符号判断）
    """
    if not text:
        return False
    
    text = text.strip()
    if not text:
        return False
    
    # 句子结束符
    sentence_endings = ('.', '!', '?', '。', '！', '？')
    # 句子内停顿标记（表示句子未完成）
    mid_sentence_stops = (',', ';', ':', '，', '；', '：', '…', '--', '—')
    
    last_char = text[-1]
    
    # 如果以逗号、分号、冒号等结尾，肯定不完整
    if last_char in mid_sentence_stops:
        return True
    
    # 如果不以句子结束符结尾，不完整
    if last_char not in sentence_endings:
        return True
    
    # 以句子结束符结尾，认为是完整的
    return False


def merge_complete_sentences(subs_iter):
    """
    智能合并字幕：优先保证完整句子。
    
    策略：
    1. 收集字幕片段，检查是否以句子结束符（.!?）结尾
    2. 如果以逗号、分号等结尾，或不以标点结尾，继续收集
    3. 如果缓冲区中既有完整句子又有不完整句子，分割输出
    4. 如果文本太长，在句子边界处智能分割
    """
    MAX_CHARS = 200  # 单个字幕最大字符数
    
    buffer = []  # 待合并的字幕片段
    
    for subtitle in subs_iter:
        subtitle.text = subtitle.text.strip()
        
        if len(subtitle.text) == 0:
            continue
        
        buffer.append(subtitle)
        
        # 合并当前缓冲区内容
        merged_text = ' '.join(seg.text for seg in buffer)
        
        # 检查是否太长，需要强制输出
        if len(merged_text) > MAX_CHARS:
            # 太长了，检查是否可以在句子边界处分割
            complete_part, incomplete_part = split_at_last_complete_sentence(merged_text)
            
            if complete_part:
                # 有完整部分，输出完整部分，保留不完整部分
                complete_subs, incomplete_subs = split_buffer_at_text_position(
                    buffer, len(complete_part)
                )
                
                if complete_subs:
                    yield create_merged_subtitle(complete_subs)
                
                buffer = incomplete_subs
            else:
                # 没有完整部分，强制分割
                split_buffer = find_best_split(buffer, MAX_CHARS)
                for sub_buffer in split_buffer[:-1]:
                    if sub_buffer:
                        yield create_merged_subtitle(sub_buffer)
                buffer = split_buffer[-1] if split_buffer else []
            continue
        
        # 检查文本是否不完整
        if is_sentence_incomplete(merged_text):
            # 不完整，继续收集
            continue
        
        # 文本是完整的句子，可以输出
        yield create_merged_subtitle(buffer)
        buffer = []
    
    # 处理剩余的缓冲区
    if buffer:
        merged_text = ' '.join(seg.text for seg in buffer)
        
        # 如果剩余内容不完整，也要输出（这是最后的内容了）
        # 但如果包含完整句子+不完整句子，需要分割
        complete_part, incomplete_part = split_at_last_complete_sentence(merged_text)
        
        if complete_part and incomplete_part:
            # 有完整部分和不完整部分，需要分割输出
            complete_subs, incomplete_subs = split_buffer_at_text_position(
                buffer, len(complete_part)
            )
            
            if complete_subs:
                yield create_merged_subtitle(complete_subs)
            
            if incomplete_subs:
                yield create_merged_subtitle(incomplete_subs)
        else:
            # 全部输出（要么全完整，要么全不完整但是最后了）
            yield create_merged_subtitle(buffer)


def split_buffer_at_text_position(buffer, target_length):
    """
    在指定的文本长度位置分割缓冲区。
    返回：(前半部分字幕列表, 后半部分字幕列表)
    """
    if not buffer:
        return [], []
    
    accumulated_len = 0
    split_index = -1
    split_offset = 0
    
    for i, sub in enumerate(buffer):
        sub_len = len(sub.text)
        
        # 计算加上这个字幕后的长度（考虑空格）
        if accumulated_len > 0:
            accumulated_len += 1  # 空格
        
        if accumulated_len + sub_len >= target_length:
            # 分割点在这个字幕中或之后
            split_index = i
            split_offset = target_length - accumulated_len
            break
        
        accumulated_len += sub_len
    
    if split_index == -1:
        # 没找到分割点，全部归为前半部分
        return buffer, []
    
    # 构建前半部分
    complete_buffer = buffer[:split_index].copy()
    
    # 处理分割点所在的字幕
    split_sub = buffer[split_index]
    
    if split_offset > 0 and split_offset < len(split_sub.text):
        # 需要把这个字幕分成两部分
        before_text = split_sub.text[:split_offset].strip()
        after_text = split_sub.text[split_offset:].strip()
        
        if before_text:
            complete_buffer.append(Subtitle(split_sub.start, split_sub.end, before_text))
        
        # 构建后半部分
        incomplete_buffer = []
        if after_text:
            incomplete_buffer.append(Subtitle(split_sub.start, split_sub.end, after_text))
        
        if split_index + 1 < len(buffer):
            incomplete_buffer.extend(buffer[split_index + 1:])
    else:
        # 分割点刚好在字幕边界
        if split_offset <= 0:
            # 分割点在这个字幕之前
            incomplete_buffer = buffer[split_index:]
        else:
            # 分割点在这个字幕之后
            complete_buffer.append(split_sub)
            incomplete_buffer = buffer[split_index + 1:] if split_index + 1 < len(buffer) else []
    
    return complete_buffer, incomplete_buffer


def find_best_split(buffer, max_chars):
    """
    在缓冲区中找到最佳分割点，优先在句子边界处分割。
    
    返回分割后的多个子缓冲区列表。
    """
    sentence_endings = ('.', '!', '?', '。', '！', '？')
    result = []
    current_batch = []
    current_length = 0
    
    for subtitle in buffer:
        text = subtitle.text
        text_len = len(text)
        
        # 检查添加这个字幕后是否会超长
        if current_length + text_len + 1 > max_chars and current_batch:
            # 超长了，先输出当前批次
            result.append(current_batch)
            current_batch = [subtitle]
            current_length = text_len
        else:
            # 还没超长，继续累加
            current_batch.append(subtitle)
            current_length += text_len + 1  # +1 for space
        
        # 如果当前字幕以句子结束符结尾，且长度合适，可以考虑在这里分割
        if text.rstrip().endswith(sentence_endings) and current_length >= 30:
            # 这是一个好的分割点
            if current_length <= max_chars:
                result.append(current_batch)
                current_batch = []
                current_length = 0
    
    # 添加剩余的
    if current_batch:
        result.append(current_batch)
    
    return result


def create_merged_subtitle(buffer):
    """
    从缓冲区创建合并后的字幕对象。
    """
    if not buffer:
        return None
    
    merged_start = buffer[0].start
    merged_end = buffer[-1].end
    merged_text = ' '.join(seg.text for seg in buffer)
    
    return Subtitle(merged_start, merged_end, merged_text)


def process_srt(file_path, new_file_path):
    text = ""
    with open(file_path, "r", encoding="utf8") as file:
        srtstring = file.read()
        srt = SimpleSrt(srtstring)
        subs = dedupe_yt_srt(srt.subs)
        subs = remove_sound_effects(subs)
        subs = merge_complete_sentences(subs)
        text = subs_to_text(subs)

    with open(new_file_path, "w", encoding="utf8") as new_file:
        new_file.write(text.strip())