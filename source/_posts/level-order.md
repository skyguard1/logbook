---
title: "图解二叉树的层序遍历：队列里的 4 为什么还不能取？"
date: 2026-12-22 14:10:00
categories:
  - 算法
  - 数据工程与系统实践
description: "队列从 [3, 8] 变成 [8, 4]，长度没变，属于当前层的节点却只剩一个。跟着动画看清层与层的分界，用 Python 的 deque 写出广度优先遍历。"
---

把二叉树想象成一张合影：第一排坐着 5，第二排坐着 3 和 8。点到 3 的名字时，它的孩子 4 就去队尾等着。等点完 8，4 已经排在最前面了。现在要不要把它也写进第二排的名单？

[二叉树的层序遍历（力扣 102）](https://leetcode.cn/problems/binary-tree-level-order-traversal/)要求从上到下，**每层单独返回一个列表**，同层从左往右。下面这棵树里，3 只有右孩子 4，8 有左孩子 7 和右孩子 9。正确结果是 `[[5], [3, 8], [4, 7, 9]]`。

<video src="/logbook/images/interview/level-order.mp4" poster="/logbook/images/interview/level-order.png" width="1280" height="720" controls playsinline preload="metadata" aria-label="二叉树层序遍历动画：第二轮只取 3 和 8，新入队的 4、7、9 在第三轮依次取出。"><track kind="captions" srclang="zh-CN" label="简体中文" src="/logbook/images/interview/level-order.vtt"></video>

[单独播放（36 秒，普通话）](/images/interview/level-order.mp4) · [中文字幕](/images/interview/level-order.vtt)

在**第 13 秒**暂停：右边队列里有 `8` 和 `4`，但这一层只剩一个名额。为什么黄色的 `8` 可以出队，白色的 `4` 却要等到下一轮？

## 队列管顺序，谁来管分层？

广度优先搜索（BFS）用先进先出的队列。取出一个父节点，就把它的左孩子、右孩子依次送到队尾。这样，先入队的 8 一定会排在后来入队的 4 前面。

但先后顺序里没有换行符。如果用一个 `while queue` 把节点全部取完，你能得到正确的访问顺序 `5、3、8、4、7、9`，却还不知道在哪儿分行。

解决办法是**每轮开始时只读一次队列长度**，记作 `size`。这一轮恰好取 `size` 个节点，后面新来的都不计入本轮。表里队首在左，最后一列是正在填写的这一行。

| 轮次 | 取出 | 孩子入队后的队列 | 本轮还要取 | 当前行 |
| --- | --- | --- | --- | --- |
| 1 | 5 | `[3, 8]` | 0 | `[5]` |
| 2 | 3 | `[8, 4]` | 1 | `[3]` |
| 2 | 8 | `[4, 7, 9]` | 0 | `[3, 8]` |
| 3 | 4 | `[7, 9]` | 2 | `[4]` |
| 3 | 7 | `[9]` | 1 | `[4, 7]` |
| 3 | 9 | `[]` | 0 | `[4, 7, 9]` |

第二轮开始时队列是 `[3, 8]`，取完 3 变成 `[8, 4]`。这两次队列长度都是 2，但后一次已经混着两层的节点了。**只有一轮刚开始时，队列长度才一定等于这一整层的节点数。**

## Python：外层换行，内层取固定次数

```python
from collections import deque


class TreeNode:
    def __init__(self, val, left=None, right=None):
        self.val = val
        self.left = left
        self.right = right


def level_order(root):
    if root is None:
        return []

    queue = deque([root])
    levels = []
    while queue:
        size = len(queue)
        row = []
        for _ in range(size):
            node = queue.popleft()
            row.append(node.val)
            if node.left is not None:
                queue.append(node.left)
            if node.right is not None:
                queue.append(node.right)
        levels.append(row)
    return levels


root = TreeNode(5,
                TreeNode(3, right=TreeNode(4)),
                TreeNode(8, TreeNode(7), TreeNode(9)))
assert level_order(root) == [[5], [3, 8], [4, 7, 9]]
assert level_order(None) == []
assert level_order(TreeNode(0)) == [[0]]
assert level_order(TreeNode(1, right=TreeNode(2))) == [[1], [2]]
```

`range(size)` 的次数在进入内层循环前就定好了。直接写 `for _ in range(len(queue))` 也一样，Python 不会在每次循环时重新计算这个长度。相反，如果写成 `while len(row) < len(queue)`，右边的数字会随着出队和入队变化。试一棵只有左右两个叶子的树，第二轮取出左孩子后，两个长度都变成 1，右孩子就被错误地分到了下一行。

## 为什么每一行都会对齐？

第一轮开始时只有根节点，显然是完整的一层。假设某轮开始时队列恰好装着当前层，从左到右取完它们，每个父节点先放左孩子，再放右孩子，空孩子跳过。旧节点全部取完时，队列里留下的就恰好是从左到右的下一层。于是下一轮还能用同一条规则。

每个节点只入队、出队各一次。`deque` 两端操作耗时 O(1)，总时间为 **O(n)**。别用列表的 `pop(0)`，每次删除队首都要搬动后面的元素。设最宽的一层有 w 个节点，队列至多同时装着相邻两层的一部分，不计返回结果的额外空间为 **O(w)**。

## 追问：如果只看得见每层最右边的节点？

仍然按从左到右的顺序遍历，每轮只记最后取出的节点值即可。这棵树得到 `[5, 8, 9]`。如果去掉节点 7 和 9，第三层就只能看到 4。它来自左子树，如果从根节点出发只沿右指针走，就会错过它。

下一题{% post_link maximum-subarray 最大子数组和 %}也有两个容易混淆的量：当前这一段的和，以及到目前为止见过的最大和。
