---
title: "图解反转链表：第一个箭头掉头后，怎么找到节点 2？"
date: 2026-12-22 14:15:00
categories:
  - 算法
  - 数据工程与系统实践
description: "把 1 指向空节点只需要一行代码，却可能丢掉后面整条链。跟着三个指针反转 1 → 2 → 3，再用 Python 的 is 验证换的是连接，不是节点里的值。"
---

纸上画着 `1 → 2 → 3 → None`。现在请擦掉第一根箭头，让 `1` 指向 `None`。眼睛还能看到纸上的 `2`，程序却未必找得到它。假如手里只拿着头节点，刚才擦掉的正是通往 `2` 的唯一路径。

[反转链表（力扣 206）](https://leetcode.cn/problems/reverse-linked-list/)给出一条无环单链表的头节点，要求把连接反过来，返回新头节点。这里要得到 `3 → 2 → 1 → None`，而且**复用原来的三个节点**。

<video src="/logbook/images/interview/reverse-linked-list.mp4" poster="/logbook/images/interview/reverse-linked-list.png" width="1280" height="720" controls playsinline preload="metadata" aria-label="反转链表动画：先让 nxt 记住后继，再让 cur 指回 prev，最后移动两个指针，返回原来的尾节点 3。"><track kind="captions" srclang="zh-CN" label="简体中文" src="/logbook/images/interview/reverse-linked-list.vtt"></video>

[单独播放（36 秒，普通话）](/images/interview/reverse-linked-list.mp4) · [中文字幕](/images/interview/reverse-linked-list.vtt)

**第 4 秒**先找蓝色的 `nxt`，**第 8 秒**再看节点 1 的箭头。两端的 `None` 都表示空引用，不是两个额外的节点。

## 把链表分成两段

想象左手拿着已经反转好的链，右手拿着还没处理的链。每一轮从右手取下第一个节点，接到左手那条链的最前面。

- `prev` 握住左边的头。起初什么也没反转，所以它是 `None`。
- `cur` 握住右边的头。起初它就是传进来的 `head`。
- `nxt` 只负责临时记住右边的第二个节点。改掉 `cur.next` 后，要靠它继续往前走。

| 时刻 | 从 prev 出发 | 从 cur 出发 | 刚改过的连接 |
| --- | --- | --- | --- |
| 开始 | 空 | `1 → 2 → 3` | 无 |
| 第一轮后 | `1` | `2 → 3` | `1 → None` |
| 第二轮后 | `2 → 1` | `3` | `2 → 1` |
| 第三轮后 | `3 → 2 → 1` | 空 | `3 → 2` |

第二轮最能看清顺序。此时 `cur` 是 2，`prev` 是 1。先把 3 交给 `nxt` 保管，接着让 2 指向 1，最后才把左手移到 2、右手移到 3。整个过程中，**节点 1 的箭头再也不用动**。

## Python：保存、改向、前进

```python
class ListNode:
    def __init__(self, val, next_node=None):
        self.val = val
        self.next = next_node


def reverse_list(head):
    prev = None
    cur = head
    while cur is not None:
        nxt = cur.next
        cur.next = prev
        prev, cur = cur, nxt
    return prev


c = ListNode(3)
b = ListNode(2, c)
a = ListNode(1, b)
new_head = reverse_list(a)

assert new_head is c
assert c.next is b and b.next is a
assert a.next is None
assert reverse_list(None) is None
single = ListNode(7)
assert reverse_list(single) is single and single.next is None
```

用 `is` 可以判断两个引用是否指向同一个对象。如果只打印 `3、2、1`，把三个节点的值倒着写回去也能蒙混过关。保留 `a、b、c` 这三个引用，还能检查旧的头节点 `a` 有没有变成尾节点。

## 为什么返回 prev，而不是 cur？

每轮开始时，沿 `prev` 能走完已经反转的前缀，沿 `cur` 能走完保持原顺序的后缀。两段不重叠，合在一起恰好包含全部节点。每轮只把后缀的第一个节点搬到前缀的最前面，这个关系始终成立。

循环退出时，`cur` 正是 `None`，说明右边已经空了。全部节点都在左边，新头自然是 `prev`。如果输入一开始就是空链表，循环不执行，返回值也正好是 `None`。

每个节点只改一次连接，时间为 **O(n)**。无论链表有多长，临时引用的数量都不变，额外空间为 **O(1)**。用普通递归也能反转，但调用栈会随链表增长到 O(n)。

## 追问：结果里为什么会出现环？

如果先执行 `prev = cur`，再执行 `cur.next = prev`，两者指着同一个节点，这一行就让它指向了自己。排查时不必打印整条链表，先看第一轮结束后 `a.next` 是不是 `None`，就能发现这个错误。

链表里每一步只有一个后继。到了{% post_link level-order 二叉树的层序遍历 %}，要保存的可能是一整排还没访问的节点。
