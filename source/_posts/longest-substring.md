---
title: "图解无重复字符的最长子串：第二个 a 出现时，左边界该动吗？"
date: 2026-12-22 14:20:00
categories:
  - 算法
  - 数据工程与系统实践
description: "在 abbac 里，第二个 b 要把左边界推到 2，第二个 a 却不该让它退回 1。用一段窗口动画看清 max 的作用，再用 Python 找出最长的无重复子串。"
---

`abbac` 里有两个 `a`，也有两个 `b`。如果看到重复字符，就把左边界移到它上次出现的位置之后，最后会得到长度 **4**。可仔细看看那段 `bbac`，两个 `b` 怎么都回来了？

[无重复字符的最长子串（力扣 3）](https://leetcode.cn/problems/longest-substring-without-repeating-characters/)要找一段**连续**的字符，段内每个字符只出现一次，返回最大长度。不能跳过中间的字符。这个例子里最长的一段是 `bac`，长度为 **3**。

<video src="/logbook/images/interview/longest-substring.mp4" poster="/logbook/images/interview/longest-substring.png" width="1280" height="720" controls playsinline preload="metadata" aria-label="滑动窗口动画：第二个 b 把左端推到下标 2，第二个 a 不改变左端，加入 c 后得到 bac。"><track kind="captions" srclang="zh-CN" label="简体中文" src="/logbook/images/interview/longest-substring.vtt"></video>

[单独播放（28 秒，普通话）](/images/interview/longest-substring.mp4) · [中文字幕](/images/interview/longest-substring.vtt)

**第 8 秒**和**第 16 秒**各遇到一次重复。先找上一个相同字符，再看它还在不在框里。

## 两次重复，只有一次需要缩窗

用 `left` 和 `right` 圈出当前子串，两端都算在内。右端每次走一格。左端有一个任务：在窗口内没有重复字符的前提下，尽量靠左。

| 右端下标 | 读入 | 上次出现 | 调整后的左端 | 窗口 | 历史最长 |
| --- | --- | --- | --- | --- | --- |
| 0 | a | 未见过 | 0 | `a` | 1 |
| 1 | b | 未见过 | 0 | `ab` | 2 |
| 2 | b | 1 | 2 | `b` | 2 |
| 3 | a | 0 | 2 | `ba` | 2 |
| 4 | c | 未见过 | 2 | `bac` | 3 |

读到第二个 `b` 前，窗口是 `ab`。如果只把左边的 `a` 移出去，剩下的还是 `bb`。旧 `b` 在下标 1，左端最少要走到下标 2。

再读到 `a` 时，旧的 `a` 在下标 0，已经在窗口外了。如果把左端从 2 退到 `0 + 1`，窗口就会变成 `bba`。**以前见过，不等于现在还在窗口里。**

## 一行 `max` 同时守住两条边界

处理字符 `ch` 之前，窗口里的字符互不相同。加进来的字符最多和其中一个冲突。设它上一次出现的位置是 `prev`，没出现过就取 `-1`。

- 左端至少是 `prev + 1`，这样才能排除旧的 `ch`。
- 左端也不能小于原来的 `left`。之前更靠左的起点已经包含重复字符，往右多读一个字符并不能消除那次重复。

所以取 `max(left, prev + 1)`。它是满足两个条件的最小起点，得到的就是**以当前右端结尾的最长合法子串**。把所有右端的答案比较一遍，就有了全局最长长度。

## Python：先读旧位置，再记新位置

```python
def length_of_longest_substring(s: str) -> int:
    last = {}
    left = best = 0
    for right, ch in enumerate(s):
        prev = last.get(ch, -1)
        left = max(left, prev + 1)
        last[ch] = right
        best = max(best, right - left + 1)
    return best


assert length_of_longest_substring("abbac") == 3
assert length_of_longest_substring("abba") == 2
assert length_of_longest_substring("aaaa") == 1
assert length_of_longest_substring("猫鱼猫鸟") == 3
assert length_of_longest_substring("") == 0
```

`right - left + 1` 里的 `+ 1` 可以拿单字符测试：左右端都是 0，窗口仍有一个字符。字典只保留每个字符最近一次出现的下标，不用逐个删除窗外记录。设字符串长度为 n，不同字符数为 k，平均时间为 **O(n)**，额外空间为 **O(k)**。

## 追问：要返回子串本身呢？

在循环前设 `start = 0`。每次窗口长度**严格大于** `best` 时，同时更新 `best` 和 `start = left`，最后再切一次 `s[start:start + best]`。相同长度时不更新，就保留最先找到的那一段。

别在每次破纪录时都复制子串。如果整串字符都不同，依次复制的长度会是 `1、2、…、n`，总复制量又回到了 O(n²)。

下一题{% post_link reverse-linked-list 反转链表 %}也只向前扫一遍，不过这次要在走过的地方把箭头反过来。
