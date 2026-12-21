---
title: "图解 LRU 缓存：四只猫，三个座位"
date: 2026-12-21 10:30:00
categories:
  - 算法
  - 数据工程与系统实践
description: "A、B、C 依次入座，刚刚又访问了 A。现在 D 来了，谁该让座？跟着猫咪动画走完七步，再用 Python 实现一个读写平均耗时 O(1) 的 LRU 缓存。"
---

候车站只有三个座位。A、B、C 依次坐下，你又叫了一声 A。现在 D 来了，最早入座的 A 要让位吗？

看动画时，盯住**最右边的座位**。新来的猫坐最左边。叫到已经入座的猫时，它也会挪到最左边，其他猫保持原来的相对顺序。

<details open>
<summary>猫咪换座动画：约 21 秒循环播放（点击收起或展开）</summary>

{% img /images/lru-cache/cat-station.gif 1280 720 '"LRU 猫咪候车站" "A 被访问后移到队首，D 入座时，队尾的 B 让座。"' %}

</details>

## 为什么走的是 B？

**LRU（Least Recently Used）淘汰的是上一次使用时间最早的那一项。** 它只关心你上次什么时候用过这个键，不关心它一共被用过多少次。

如果按先入先出（FIFO）排队，A 最早进来，当然最早离开。但在 LRU 里，第 4 步读取 A 就改变了顺序。此时 A 刚用过，C 在第 3 步用过，只有 B 从第 2 步起就没再被碰过。

下面从空缓存开始。`put` 写入或更新一个键，`get` 只查缓存，查不到时不自动加载数据。表格左边是最近使用的键（MRU），右边是最久未用的键（LRU）。

| 操作 | 操作后，队首 → 队尾 | 发生了什么 |
| --- | --- | --- |
| `put(A, 1)` | A | 第一个座位有人了 |
| `put(B, 2)` | B → A | B 坐到最左边 |
| `put(C, 3)` | C → B → A | 刚好坐满，不淘汰 |
| `get(A)` | **A** → C → B | 返回 1，A 从队尾移到队首 |
| `put(D, 4)` | **D** → A → C | 新键需要座位，淘汰 B |
| `put(C, 9)` | **C** → D → A | 把 C 的值从 3 改为 9，不淘汰 |
| `get(B)` | C → D → A | 未命中，返回 `None`，顺序不变 |

> 第 5 步和第 6 步开始时，缓存都是满的。区别在于 D 是新键，而 C 已经有座位了。先判断键是否存在，再决定要不要淘汰，才能避免更新时误删其他数据。

## 怎么换座，才不用搬动整排数据？

动画里几只猫一起挪动，看起来像在移动数组元素。真用数组存这个顺序，把队尾挪到队首，最坏要移动其余所有元素。换成两种结构配合，就能让每次操作只改动少数几个位置。

- **哈希表**记录「键 → 链表节点」。查 C 时直接拿到它所在的节点，不必从头找。
- **双向链表**记录使用顺序。每个节点保存键、值和前后两个指针。命中时，把节点从原位置摘下，接到队首；淘汰时，摘下队尾节点，用它保存的键删除哈希表里的对应记录。

{% img /images/lru-cache/hash-list.png 1600 900 '"LRU 的哈希表与双向链表" "更新 C 后，链表从队首到队尾依次是 C:9、D:4、A:1。"' %}

拿第 4 步举例：起初是 `C ↔ B ↔ A`。哈希表定位 A 后，断开 B 和 A，再把 A 接到 C 前面，更新首尾指针。**C 和 B 之间的连接始终没变。**

哈希表查找、插入和删除平均耗时 O(1)，已知节点的链表摘取和插入耗时 O(1)。因此 `get` 和 `put` 的平均时间复杂度都是 **O(1)**，容量为 n 时空间复杂度为 **O(n)**。

## 用 Python 复现这七步

Python 标准库的 `OrderedDict` 可以直接调整键的顺序。这里约定左端是队首，所以 `move_to_end(key, last=False)` 移到最左边，`popitem(last=True)` 删除最右边的键值对。示例只存整数值，用 `None` 表示未命中。

```python
from collections import OrderedDict


class LRUCache:
    def __init__(self, capacity: int):
        if capacity < 0:
            raise ValueError("容量不能为负数")
        self.capacity = capacity
        self.data = OrderedDict()

    def get(self, key):
        if key not in self.data:
            return None
        self.data.move_to_end(key, last=False)
        return self.data[key]

    def put(self, key, value: int):
        if self.capacity == 0:
            return
        if key not in self.data and len(self.data) == self.capacity:
            self.data.popitem(last=True)
        self.data[key] = value
        self.data.move_to_end(key, last=False)


cache = LRUCache(3)
cache.put("A", 1)
cache.put("B", 2)
cache.put("C", 3)
print(cache.get("A"))  # 1
cache.put("D", 4)
cache.put("C", 9)
print(cache.get("B"))  # None
print(list(cache.data.items()))  # [('C', 9), ('D', 4), ('A', 1)]
```

试着删掉读取 A 的那一行再推演一次：D 到来时，队尾会变成 A，最后读取 B 就会命中。注意，**读缓存也会修改顺序**。如果多个线程共享这个对象，要把查找、换位和可能发生的淘汰作为一次完整操作来保护。

## 哪种访问模式会让 LRU 次次落空？

还是三个座位，这次让四只猫严格按 `A → B → C → D → A → B → C → D` 的顺序轮流来。D 挤走 A，紧接着就要用 A；A 又挤走 B，紧接着就要用 B。如果每次未命中都把数据加载进缓存，即使反复循环，命中率也始终是 **0%**。

LRU 适合刚用过的数据很快还会再用的场景。遇到一次性的大批量扫描，可以让这类请求绕过热点缓存。至于数据多久以后不再有效，则要另设过期时间（TTL）：即使某个键一直在队首，它的值也可能已经过期。

延伸阅读：{% post_link es/Elasticsearch查询缓存深入探究 %}，看看搜索引擎如何决定哪些查询值得缓存。


