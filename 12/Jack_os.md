# Nand2Tetris Jack OS：設計與運作原理

> 本文件以 nand2tetris 第 12 章（Project 12）的 **Jack OS** 為主題，說明它在 Hack 軟硬體堆疊中的位置、八個 OS 類別的資料結構與演算法，以及一個 Jack 程式從開機、初始化到呼叫 OS 服務的完整流程。
>
> 程式碼參考：[ccc115a/co — nand2tetris/12](https://github.com/ccc115a/co/tree/main/nand2tetris/12)  
> 教材參考：Nand2Tetris Chapter 12 "Operating System" 投影片、*The Elements of Computing Systems*（Nisan & Schocken）

---

## 目錄

1. [Jack OS 是什麼](#1-jack-os-是什麼)
2. [在 Nand2Tetris 堆疊中的位置](#2-在-nand2tetris-堆疊中的位置)
3. [整體架構與模組依賴](#3-整體架構與模組依賴)
4. [記憶體地圖與記憶體映射 I/O](#4-記憶體地圖與記憶體映射-io)
5. [開機流程：從 ROM[0] 到 Main.main](#5-開機流程從-rom0-到-mainmain)
6. [各模組的設計與運作原理](#6-各模組的設計與運作原理)
   - [6.1 Memory：堆積配置器](#61-memory堆積配置器)
   - [6.2 Array：最精簡的陣列](#62-array最精簡的陣列)
   - [6.3 String：固定容量字串](#63-string固定容量字串)
   - [6.4 Math：用軟體實作算術](#64-math用軟體實作算術)
   - [6.5 Screen：記憶體映射繪圖](#65-screen記憶體映射繪圖)
   - [6.6 Output：文字模式終端機](#66-output文字模式終端機)
   - [6.7 Keyboard：輪詢式輸入](#67-keyboard輪詢式輸入)
   - [6.8 Sys：啟動、停機與系統服務](#68-sys啟動停機與系統服務)
7. [貫穿整個 OS 的設計原則](#7-貫穿整個-os-的設計原則)
8. [執行範例：一個 OS 呼叫如何穿越各層](#8-執行範例一個-os-呼叫如何穿越各層)
9. [測試與建置](#9-測試與建置)
10. [已知限制與實作差異](#10-已知限制與實作差異)
11. [專案結構](#11-專案結構)
12. [參考資料](#12-參考資料)

---

## 1. Jack OS 是什麼

Jack OS 是 nand2tetris Part II 的最後一個專案。它不是 Linux、Windows 那種具有核心模式、中斷、虛擬記憶體與檔案系統的完整作業系統，而是一組**以 Jack 語言撰寫的執行期函式庫（runtime library）**，負責把 Hack 硬體的原始能力包裝成高階語言可以使用的服務。

它由八個類別組成：

| 類別 | 主要服務 | 對應的硬體／抽象 |
|------|----------|------------------|
| `Math` | 乘法、除法、平方根、絕對值、最大／最小值 | Hack ALU 沒有乘除法指令，需軟體實作 |
| `Memory` | `peek`、`poke`、`alloc`、`deAlloc` | RAM 與 heap |
| `Array` | 建立與釋放陣列 | `Memory.alloc`／`deAlloc` 的薄包裝 |
| `String` | 字串建立、字元存取、整數轉換 | `Array` 緩衝區 |
| `Screen` | 畫點、線、矩形、圓 | 16384–24575 的螢幕記憶體映射 |
| `Output` | 字元、字串、整數輸出、游標控制 | 5×7 點陣字型＋螢幕記憶體 |
| `Keyboard` | 按鍵、讀取一行、讀取整數 | 24576 的鍵盤暫存器 |
| `Sys` | 初始化、`halt`、`wait`、`error` | 系統啟動與基本控制 |

Jack OS 的關鍵特色是：**它和應用程式一樣，都是被編譯成 VM code 的普通 Jack 程式**。OS 沒有特權指令、沒有系統呼叫指令、沒有中斷向量；應用程式呼叫 `Output.printString` 就只是一次普通的函式呼叫。

---

## 2. 在 Nand2Tetris 堆疊中的位置

Nand2Tetris 的軟體堆疊可以簡化成：

```text
┌─────────────────────────────────────┐
│ Jack 應用程式（Main.jack）           │
├─────────────────────────────────────┤
│ Jack OS（Math、Memory、Screen…）     │
├─────────────────────────────────────┤
│ Jack 編譯器                          │
│   Jack → VM code（.vm）              │
├─────────────────────────────────────┤
│ VM 翻譯器                            │
│   VM code → Hack assembly（.asm）    │
├─────────────────────────────────────┤
│ 組譯器                               │
│   Hack assembly → machine code       │
├─────────────────────────────────────┤
│ Hack 硬體                             │
│   CPU、RAM、Screen、Keyboard         │
└─────────────────────────────────────┘
```

幾個重要觀念：

- **OS 不是獨立的核心程式**。編譯時，OS 的 `.vm` 檔和應用程式的 `.vm` 檔一起被翻譯、一起放進 ROM。
- **OS 與應用程式在同一權限層級執行**。沒有 user mode／kernel mode 的切換，也沒有記憶體保護。
- **OS 的「系統呼叫」只是函式呼叫**。例如 `Math.multiply(x, y)` 編譯後就是 `call Math.multiply 2`。
- **OS 的抽象讓程式設計師不必直接碰硬體**。應用程式不需要知道螢幕位址是 16384，也不需要知道鍵盤暫存器是 24576。

---

## 3. 整體架構與模組依賴

八個模組之間有清楚的上下層關係。越底層的模組越接近硬體，越上層的模組越接近應用程式：

```text
                         ┌──────────────┐
                         │   Main.main  │
                         └──────┬───────┘
          ┌──────────────┬──────┴──────┬──────────────┐
          ▼              ▼             ▼              ▼
      Keyboard        Output         Screen          Math
          │              │             │              │
          │              ▼             ▼              │
          └──────────► String ─────► Array ◄──────────┘
                                        │
                                        ▼
                                     Memory
```

| 模組 | 依賴 | 說明 |
|------|------|------|
| `Memory` | 無（直接操作 RAM） | 最底層的 heap 管理器 |
| `Array` | `Memory` | `new`／`dispose` 的薄包裝 |
| `Math` | `Array`、`Memory` | 用 `Array` 存放 2 的冪次表 |
| `String` | `Array`、`Math`、`Memory` | 字元緩衝區；`setInt` 使用 `*`／`/` 而呼叫 `Math` |
| `Screen` | `Math` | 遮罩查表與平方根 |
| `Output` | `Math`、`String`、`Array`、`Memory` | 位址計算使用 `*`／`/`；整數輸出使用 `String` |
| `Keyboard` | `Output`、`String` | 回顯字元、累積一行輸入 |
| `Sys` | 全部 | 依序初始化，最後呼叫 `Main.main()` |

- `Memory` 是最底層：管理 heap，其他模組需要動態記憶體時都依賴它。
- `Array` 包裝 `Memory.alloc`／`deAlloc`，是 `String`、`Math`、`Output` 的基礎。
- `Math` 需要 `Array` 來存放 2 的冪次表；`Screen` 需要 `Math` 來做遮罩與平方根。
- `String` 需要 `Array` 作為字元緩衝區；`Output` 需要 `String` 來輸出整數。
- `Output` 的 `cursor_y * 32 * 11 + cursor_x / 2` 等位址計算會用到 `Math.multiply`／`divide`，因此也依賴 `Math`。
- `Keyboard` 需要 `Output` 來回顯字元、需要 `String` 來累積一行輸入。
- `Sys` 站在最上層，負責依序初始化所有模組，最後呼叫 `Main.main()`。

這種分層讓每個模組可以**單獨測試**：例如 `MathTest` 只測 `Math`，`MemoryTest` 只測配置器，不需要把整個 OS 跑起來。

---

## 4. 記憶體地圖與記憶體映射 I/O

Hack 電腦有 32K 個 16-bit word 的 RAM（位址 0–32767）。OS 與應用程式共同使用這塊空間，配置如下：

| 位址範圍 | 大小 | 用途 |
|----------|------|------|
| 0–15 | 16 words | CPU 暫存器 R0–R15；VM 的 SP、LCL、ARG、THIS、THAT 等 |
| 16–255 | 240 words | 靜態變數（static variables） |
| 256–2047 | 1792 words | VM 執行堆疊（stack） |
| 2048–16383 | 14336 words | 動態配置 heap |
| 16384–24575 | 8192 words | 螢幕記憶體映射（512×256 像素） |
| 24576 | 1 word | 鍵盤記憶體映射 |
| 24577–32767 | 8191 words | 未使用 |

### 4.1 記憶體映射 I/O

Hack 沒有獨立的 I/O 指令。螢幕與鍵盤被直接映射到 RAM 位址：

- 讀寫 `RAM[16384..24575]` 就等於讀寫螢幕上的像素。
- 讀取 `RAM[24576]` 就等於讀取目前按下的鍵。

Jack OS 利用一個常見技巧來直接存取這些位址：

```jack
let screen = 16384;   // screen 是一個 Array，值為 16384
let screen[address] = value;
```

在 Jack 中，`screen[address]` 會編譯成「基底位址 + 位移」，因此等價於直接存取 `RAM[16384 + address]`。`Memory.peek`／`poke` 也是同一個原理：

```jack
function int peek(int address) {
    return memory[address];   // memory = 0
}

function void poke(int address, int value) {
    let memory[address] = value;
}
```

`memory` 被設為 0，所以 `memory[address]` 就是 `RAM[address]`。這是 Hack 平台上實作「直接記憶體存取」的標準手法。

### 4.2 為什麼 heap 從 2048 開始？

Hack VM 的堆疊從 256 開始，往上成長；heap 從 2048 開始，避免與堆疊碰撞。heap 的大小是：

```text
16384 - 2048 = 14336 words
```

這 14336 個 word 就是 `Memory` 模組管理的全部動態記憶體。對一個教學用平台來說，這個容量很小，因此配置器的效率與碎片管理很重要。

---

## 5. 開機流程：從 ROM[0] 到 Main.main

Nand2Tetris 對開機有一個明確的「合約」：

1. **硬體合約**：電腦重置後，CPU 從 `ROM[0]` 開始執行。
2. **VM 合約**：`ROM[0]` 放置一段機器碼，內容等價於：
   ```text
   SP = 256
   call Sys.init
   ```
3. **OS 合約**：`Sys.init` 初始化所有 OS 模組，然後呼叫 `Main.main()`。

官方的 `Sys.init` 順序如下：

```jack
function void init() {
    do Memory.init();     // 1. 先建立 heap 與 free list
    do Math.init();       // 2. 建立 2 的冪次表（需要 Memory）
    do Screen.init();     // 3. 初始化螢幕基底與顏色
    do Output.init();     // 4. 初始化游標與字型（需要 Memory）
    do Keyboard.init();   // 5. 初始化鍵盤位址
    do Main.main();       // 6. 執行使用者程式
    do Sys.halt();        // 7. 程式結束後停機
}
```

完整的開機時序：

```text
RESET
  │
  ▼
ROM[0]：SP = 256；call Sys.init
  │
  ▼
Sys.init
  ├─ Memory.init()   建立 freeList，將 2048–16383 視為一個大空閒區塊
  ├─ Math.init()     配置 powers_of_two[16]
  ├─ Screen.init()   設定 screen = 16384、預設顏色
  ├─ Output.init()   建立 charMaps、charMasks，游標歸零
  ├─ Keyboard.init() 設定 keyboard = 24576
  ├─ Main.main()     執行應用程式
  └─ Sys.halt()      無限迴圈，停止執行
```

> **注意**：本專案 `src/Sys.jack` 的順序是 `Math → Output → Screen → Keyboard → Memory`，和官方順序不同。由於 `Math.init()` 與 `Output.init()` 都會呼叫 `Array.new()`（進而呼叫 `Memory.alloc()`），若 `Memory.init()` 尚未執行，free list 還沒有建立，配置行為會不正確。實際使用時應把 `Memory.init()` 移到最前面。詳見[第 10 節](#10-已知限制與實作差異)。

---

## 6. 各模組的設計與運作原理

### 6.1 Memory：堆積配置器

`Memory` 是整個 OS 最核心的模組。它管理 2048–16383 的 heap，提供：

| 函式 | 功能 |
|------|------|
| `init()` | 初始化 free list |
| `peek(address)` | 讀取任意 RAM 位址 |
| `poke(address, value)` | 寫入任意 RAM 位址 |
| `alloc(size)` | 從 heap 配置 `size` 個 word，回傳使用者指標 |
| `deAlloc(object)` | 釋放物件，將空間還給 free list |

#### 6.1.1 資料結構：空閒區塊鏈結串列

所有未被使用的記憶體區塊被串成一個**依位址排序的單向鏈結串列**（free list）。每個空閒區塊的結構如下：

```text
空閒區塊（free block）
位址相對位置    內容
─────────────────────────────
+0              size：區塊總長度（包含 2 個 header word）
+1              next：下一個空閒區塊的位址（null 表示串列結束）
+2              user area：可用空間
+3              ...
```

已配置區塊的結構則比較精簡：

```text
已配置區塊（allocated block）
位址相對位置    內容
─────────────────────────────
-1              size：區塊總長度（包含 1 個 header word）
+0              user area：使用者可用空間 ← alloc 回傳的指標
+1              ...
```

注意兩者的差異：

- 空閒區塊需要 **2 個 header word**：一個存大小，一個存下一個空閒區塊的位址。
- 已配置區塊只需要 **1 個 header word**：大小。
- `alloc` 回傳的是「使用者空間」的起始位址，也就是 header 的下一個 word。

`Memory.init()` 會把整個 heap 初始化成一個巨大的空閒區塊：

```jack
let memory = 0;
let freeList = 2048;
let NO_BLOCK = 16384;

let freeList[FL_LENGTH] = 16384 - 2048;  // 14336
let freeList[FL_NEXT] = null;
```

#### 6.1.2 `alloc(size)`：best-fit 配置

配置流程分三步：

**步驟一：尋找最適合的空閒區塊（best fit）**

`best_fit(size)` 走訪整個 free list，找出「可用空間 ≥ size，且最小」的區塊。可用空間的計算是 `block[FL_LENGTH] - 1`，因為如果整個區塊都給出去，原本的 2 個 header word 中會有 1 個變成已配置區塊的 header，另 1 個可以當使用者資料。

```text
best_fit(size):
    best_block = NO_BLOCK
    best_size  = 14336
    prev       = null
    cur        = freeList

    while cur != null:
        cur_size = cur[FL_LENGTH] - 1
        if cur_size >= size and cur_size < best_size:
            best_block = prev
            best_size  = cur_size
        prev = cur
        cur  = cur[FL_NEXT]

    return best_block    // 回傳「最佳區塊的前一個區塊」
```

回傳「前一個區塊」是為了方便從單向鏈結串列中摘除最佳區塊。

**步驟二：分割區塊（`do_alloc`）**

找到區塊後，判斷是否大到可以分割：

```text
if block[FL_LENGTH] > size + 1 + 2:
    # 可以分割成「已配置區塊」與「剩餘空閒區塊」
    next_block = block + size + 1
    next_block[FL_LENGTH] = block[FL_LENGTH] - (size + 2)
    next_block[FL_NEXT]   = block[FL_NEXT]

    allocated = block + 1
    allocated[ALLOC_SIZE] = size + 1
else:
    # 剩餘空間不足以形成一個有意義的空閒區塊，整塊給出去
    allocated = block + 1
    allocated[ALLOC_SIZE] = block[FL_LENGTH]
```

條件中的 `size + 1` 是已配置區塊的大小（1 個 header + `size` 個使用者 word），`+2` 是剩餘空閒區塊至少需要的 2 個 header word。

**步驟三：更新 free list 並回傳使用者指標**

```text
alloc(size):
    prev = best_fit(size)
    if prev == NO_BLOCK:
        return failure
    if prev == null:
        found = freeList
        freeList = do_alloc(found, size)
    else:
        found = prev[FL_NEXT]
        prev[FL_NEXT] = do_alloc(found, size)
    return found + 1
```

#### 6.1.3 `deAlloc(object)`：釋放與合併

釋放時，`object` 指向使用者空間，所以要先回到 header：

```text
deAlloc(object):
    alloc_size = object[ALLOC_SIZE]   // object[-1]
    block = object - 1

    prev = find_prev_free(block)

    if prev == null:
        // block 在 free list 最前面
        block[FL_LENGTH] = alloc_size
        block[FL_NEXT]   = freeList
        freeList         = block
        prev             = block
    else if prev + prev[FL_LENGTH] == block:
        // 與前一個空閒區塊相鄰 → 合併
        prev[FL_LENGTH] = prev[FL_LENGTH] + alloc_size
    else:
        // 不相鄰 → 插入 prev 之後
        block[FL_LENGTH] = alloc_size
        block[FL_NEXT]   = prev[FL_NEXT]
        prev[FL_NEXT]    = block
        prev             = block

    // 再檢查是否與下一個空閒區塊相鄰
    if prev + prev[FL_LENGTH] == prev[FL_NEXT]:
        next = prev[FL_NEXT]
        prev[FL_LENGTH] = prev[FL_LENGTH] + next[FL_LENGTH]
        prev[FL_NEXT]   = next[FL_NEXT]
```

`find_prev_free(object)` 沿著 free list 找到「位址小於 object 的最後一個空閒區塊」。因為 free list 按位址排序，這個搜尋可以正確找出 object 的前鄰居。

合併（coalescing）是這個配置器的重要設計。如果只把釋放的區塊插回串列而不合併，反覆 `alloc`／`deAlloc` 會產生大量細碎的空閒區塊；即使總空閒空間足夠，也可能找不到連續的大區塊。合併可以降低**外部碎片**。

#### 6.1.4 複雜度與取捨

| 操作 | 時間複雜度 | 說明 |
|------|------------|------|
| `alloc` | O(n) | 需要走訪 free list 找 best fit |
| `deAlloc` | O(n) | 需要找前一個空閒區塊 |
| `peek`／`poke` | O(1) | 直接記憶體存取 |

這個實作比教材建議的版本更完整：教材提出 first-fit 或不合并的簡單做法，本實作使用 **best-fit + 相鄰合併**，空間利用率較好，但搜尋成本較高。

#### 6.1.5 已知限制

- **沒有記憶體壓縮（compaction）**：合併只能處理相鄰區塊，無法消除外部碎片。
- **沒有 `realloc`**：字串或陣列不能動態長大。
- **配置失敗的處理不完整**：若 `best_fit` 找不到區塊，`alloc` 會把 `found_block` 設為 `null`，最後回傳 `found_block + 1`，也就是位址 `1`，而不是 `null`。呼叫端若沒有檢查，可能寫入錯誤位址。
- **不檢查 `size` 的合法性**：`size <= 0` 的行為未定義。
- **`Memory.init()` 必須最早執行**：free list 未初始化前不能呼叫 `alloc`。

---

### 6.2 Array：最精簡的陣列

`Array` 是 Jack 語言中陣列型別的底層實作。它幾乎沒有邏輯，只是 `Memory.alloc`／`deAlloc` 的包裝：

```jack
class Array {
    function Array new(int size) {
        return Memory.alloc(size);
    }

    method void dispose() {
        do Memory.deAlloc(this);
        return;
    }
}
```

設計重點：

- `Array.new` 是 **function**，不是 constructor。因為陣列沒有 instance 欄位，不需要初始化物件狀態；它只需要一塊連續記憶體。
- 陣列在記憶體中就是一段連續的 word，**沒有長度欄位、沒有型別資訊、沒有邊界檢查**。
- `arr[i]` 直接對應 `base + i`，長度由程式設計師自行追蹤。
- `dispose()` 的 `this` 就是 `alloc` 回傳的使用者指標，剛好是 `Memory.deAlloc` 期望的參數。

這種設計非常省記憶體，但也意味著越界存取不會被偵測，錯誤可能直接破壞其他物件。

---

### 6.3 String：固定容量字串

`String` 是 Jack 的字串型別。每個 `String` 物件有三個欄位：

```text
String 物件
+0  buffer      → 指向底層 Array
+1  buffer_len  → 緩衝區容量（建立時固定）
+2  str_len     → 目前實際長度
```

底層緩衝區：

```text
buffer:
+0  char0
+1  char1
+2  char2
...
```

#### 6.3.1 建立與基本操作

```jack
constructor String new(int maxLength) {
    if (maxLength = 0) {
        let maxLength = 1;       // 至少配置 1 個 word
    }
    let buffer = Array.new(maxLength);
    let buffer_len = maxLength;
    let str_len = 0;
    return this;
}
```

| 方法 | 行為 |
|------|------|
| `length()` | 回傳 `str_len` |
| `charAt(j)` | 回傳 `buffer[j]` |
| `setCharAt(j, c)` | 設定 `buffer[j] = c` |
| `appendChar(c)` | 若未滿，寫入 `buffer[str_len]` 並遞增 `str_len` |
| `eraseLastChar()` | 只遞減 `str_len`，不實際清除 buffer |
| `dispose()` | 釋放底層 `buffer` |

`appendChar` 在緩衝區滿時會**靜默失敗**（不報錯、不擴張）。因此 `String` 是固定容量字串，使用前必須先預估最大長度。

#### 6.3.2 字串轉整數：`intValue()`

`intValue()` 逐字元掃描，使用 Horner 法則累加：

```text
"123" → (((0 × 10 + 1) × 10 + 2) × 10 + 3) = 123
```

流程：

1. 若第一個字元是 `'-'`（ASCII 45），設為負數，從索引 1 開始。
2. 只要目前字元是數字（ASCII 48–57），就執行 `val = val * 10 + digit`。
3. 遇到第一個非數字字元就停止。

```jack
while ((i < str_len) & String.is_digit(buffer[i])) {
    let int_val = (int_val * 10) + String.digit_val(buffer[i]);
    let i = i + 1;
}
```

#### 6.3.3 整數轉字串：`setInt()`

整數轉字串的經典做法是「除以 10 取餘數」，但餘數會由低位到高位產生，而字串需要由高位到低位排列。這裡用**遞迴**解決：

```jack
method void do_set_int(int number) {
    var int q, mod;
    var char c;

    let q = number / 10;
    let mod = number - (q * 10);
    let c = String.digit_char(mod);

    if (number < 10) {
        do appendChar(c);
    } else {
        do do_set_int(q);   // 先處理高位
        do appendChar(c);   // 再追加低位
    }
}
```

例如 `setInt(123)`：

```text
do_set_int(123) → q=12, mod=3
  do_set_int(12) → q=1, mod=2
    do_set_int(1) → append('1')
    append('2')
  append('3')
結果："123"
```

#### 6.3.4 控制字元

| 函式 | 回傳值 | 意義 |
|------|--------|------|
| `newLine()` | 128 | 換行 |
| `backSpace()` | 129 | 退格 |
| `doubleQuote()` | 34 | 雙引號 `"` |

128 與 129 超出標準 ASCII 範圍，是 Jack OS 自訂的擴展碼，必須和 `Keyboard` 的按鍵碼一致。

> **依賴關係**：`String.setInt` 使用 `/` 與 `*`，Jack 編譯器會把它們編譯成 `Math.divide` 與 `Math.multiply`。因此 `String` 其實間接依賴 `Math`。

---

### 6.4 Math：用軟體實作算術

Hack 的 ALU 與指令集**沒有乘法與除法指令**。Jack 的 `*`、`/` 之所以能用，是因為編譯器會把它們改寫成對 `Math.multiply`、`Math.divide` 的呼叫；餘數則由 `Math.mod` 提供。`Math` 模組可說是把「硬體缺少的算術」用軟體補回來。

#### 6.4.1 初始化：2 的冪次表

`Math.init()` 建立一個長度 16 的陣列，存放 `2^0` 到 `2^15`：

```jack
let powers_of_two = Array.new(16);
let powers_of_two[0]  = 1;
let powers_of_two[1]  = 2;
...
let powers_of_two[15] = 16384 + 16384;   // 32768，16-bit 下位元模式為 -32768
```

這個表被 `bit(x, n)`、`two_to_the(n)`、`multiply`、`sqrt` 共用，避免重複計算。

```jack
function boolean bit(int x, int n) {
    return ~((x & powers_of_two[n]) = 0);
}
```

#### 6.4.2 乘法：移位加法

任何整數 `y` 都可以表示成二進位：

```text
y = b15·2^15 + b14·2^14 + ... + b1·2 + b0
```

因此：

```text
x × y = b0·x + b1·(2x) + b2·(4x) + ... + b15·(32768x)
```

實作時從最低位開始掃描 `y`，若該位為 1 就把目前的 `shiftedX` 加到 `sum`，然後 `shiftedX` 左移一位（乘以 2）：

```jack
function int multiply(int x, int y) {
    var int sum, shiftedX, j;

    let sum = 0;
    let shiftedX = x;
    let j = 0;

    while (j < 16) {
        if (Math.bit(y, j)) {
            let sum = sum + shiftedX;
        }
        let shiftedX = shiftedX + shiftedX;
        let j = j + 1;
    }

    return sum;
}
```

固定 16 次迭代，時間複雜度 O(16) = O(1)。結果以 16-bit 補數表示，溢位時自動取模 2^16。

#### 6.4.3 除法：遞迴二進位長除法

`divide(x, y)` 先處理符號，再對絕對值做遞迴除法：

```text
divide(x, y):
    if y > x: return 0
    q = divide(x, 2y)
    if x - 2qy < y:
        return 2q
    else:
        return 2q + 1
```

直覺是：先算出 `x ÷ (2y)` 的商 `q`，再把結果乘回 2，最後判斷是否還要加 1。遞迴深度等於商的位元數，最多 16 層。

範例 `divide(47, 7)`：

```text
divide(47, 7)
  → q = divide(47, 14)
    → q = divide(47, 28)
      → q = divide(47, 56) → 56 > 47，回傳 0
      → 47 - 0 ≥ 28，回傳 2×0+1 = 1
    → 47 - 2×1×14 = 19 ≥ 14，回傳 2×1+1 = 3
  → 47 - 2×3×7 = 5 < 7，回傳 2×3 = 6
結果：47 ÷ 7 = 6（餘數 5）
```

#### 6.4.4 餘數與平方根

```jack
function int mod(int x, int y) {
    return x - (Math.divide(x, y) * y);
}
```

平方根使用**二進位逐位元逼近**：從最高的可能位元（bit 7）開始，依序嘗試把該位設為 1，若平方後仍不超過 `x` 就保留。

```jack
function int sqrt(int x) {
    var int j, y, approx, approx_squared;

    let y = 0;
    let j = 7;                 // 16-bit 數的平方根最多 8 位元
    while (~(j < 0)) {
        let approx = y + powers_of_two[j];
        let approx_squared = approx * approx;
        if (~(approx_squared > x) & (approx_squared > 0)) {
            let y = approx;
        }
        let j = j - 1;
    }
    return y;
}
```

`approx_squared > 0` 是溢位保護：若 `approx * approx` 溢位成負數，這個條件會阻止錯誤地接受它。

`abs`、`max`、`min` 則是簡單的條件判斷。

#### 6.4.5 已知限制

- **除以 0 未處理**：`divide(x, 0)` 會遞迴到堆疊爆掉。
- **`y + y` 可能溢位**：若 `y > 16383`，`2y` 會變成負數，官方教材建議加入 `if (y > x) | (y < 0) return 0`。
- **中間乘積可能溢位**：`2*q*y`、`approx*approx` 在邊界值附近可能超出 16-bit 範圍。
- **只支援整數**：沒有浮點數。

---

### 6.5 Screen：記憶體映射繪圖

`Screen` 提供像素級繪圖。Hack 螢幕是 512×256 的黑白點陣，每個像素用 1 個 bit 表示，總共 131072 個像素，剛好是 8192 個 16-bit word。

#### 6.5.1 螢幕記憶體映射

| 參數 | 值 |
|------|-----|
| 解析度 | 512 × 256 |
| 螢幕記憶體基底 | 16384 |
| 螢幕記憶體大小 | 8192 words（16384–24575） |
| 每列 word 數 | 32（512 ÷ 16） |
| 像素 (x, y) 的 word 位址 | `y × 32 + x ÷ 16` |
| 像素 (x, y) 的 bit | `x mod 16` |

依 Hack 規格，**word 的 bit 0（LSB）對應最左邊的像素**。例如：

```text
位址 16384 的 word：
bit 15 14 13 ... 1 0
 ↑                 ↑
最右像素         最左像素
```

因此設定像素 (x, y) 的遮罩是：

```text
mask = 2^(x mod 16) = Math.two_to_the(x & 15)
```

#### 6.5.2 `drawPixel(x, y)`

```jack
function void drawPixel(int x, int y) {
    var int address, mask;

    let address = (y * 32) + (x / 16);
    let mask = Math.two_to_the(x & 15);

    if (cur_colour) {
        let screen[address] = screen[address] | mask;    // 設為黑
    } else {
        let screen[address] = screen[address] & ~mask;   // 設為白
    }
}
```

- 黑色：用 OR 把目標 bit 設為 1。
- 白色：用 AND 把目標 bit 清為 0。
- 其他 bit 不受影響。

> **本專案差異**：`src/Screen.jack` 把遮罩改成 `Math.two_to_the(15 - (x & 15))`，註解聲稱是修正 MSB/LSB 方向。但依 Hack 規格 LSB 才是左邊像素，這個改動會讓圖形**水平鏡像**。同專案的 `ScreenTest/Screen.vm` 仍使用 `x mod 16`，可作為對照。若要以官方規格為準，應改回 `Math.two_to_the(x & 15)`。詳見[第 10 節](#10-已知限制與實作差異)。

#### 6.5.3 `drawLine`：Bresenham 直線演算法

`drawLine(x1, y1, x2, y2)` 先確保 `x1 <= x2`，再依直線方向分派：

```text
if dx = 0  → drawVerticalLine
if dy = 0  → drawHorizontalLine
else       → drawDiagonalLine
```

**垂直線**：從 `y1` 到 `y2` 逐像素呼叫 `drawPixel`。

**水平線**：這是效能最佳化的重點。一條水平線可能橫跨多個 word；中間完整的 word 可以直接填入 `cur_colour`（黑色是 -1，也就是 16 個 bit 全 1；白色是 0），不需要逐像素處理。只有頭尾不對齊 word 邊界的地方才需要逐點畫。

```jack
while (~(start_addr > end_addr)) {
    let screen[start_addr] = cur_colour;   // 一次寫 16 個像素
    let start_addr = start_addr + 1;
}
```

**斜線**：使用 Bresenham 演算法。核心是維護一個誤差項：

```text
e = a·dy - b·dx
```

- 若 `e < 0`，代表目前像素偏向直線下方，x 前進一格，`e += dy`。
- 若 `e >= 0`，代表目前像素偏向直線上方，y 前進一格，`e -= dx`。

程式中的 `adyMinusbdx` 就是這個誤差項。Bresenham 的優點是**只用整數加減與比較**，不需要浮點數或除法，非常適合 Hack。

#### 6.5.4 `drawRectangle` 與 `drawCircle`

**實心矩形**：逐列呼叫 `drawHorizontalLine`。

```jack
function void drawRectangle(int x1, int y1, int x2, int y2) {
    var int y;
    let y = y1;
    while (~(y > y2)) {
        do Screen.drawHorizontalLine(x1, x2, y);
        let y = y + 1;
    }
}
```

**實心圓**：利用圓方程式 `x² + y² = r²`。對每一個垂直偏移 `dy`（從 `-r` 到 `r`），計算水平半寬：

```text
dx = floor(sqrt(r² - dy²))
```

然後畫一條從 `(cx - dx, cy + dy)` 到 `(cx + dx, cy + dy)` 的水平線。

```jack
let dy = -r;
let r_squared = r * r;
while (~(dy > r)) {
    let dx = Math.sqrt(r_squared - (dy * dy));
    do Screen.drawHorizontalLine(cx - dx, cx + dx, cy + dy);
    let dy = dy + 1;
}
```

這是「掃描線填充」的典型做法：圓形被拆成一條條水平線，每條線內部再用 word 填充加速。

#### 6.5.5 已知限制

- **沒有裁剪（clipping）**：若座標超出 0–511／0–255，會寫到螢幕記憶體之外，可能破壞其他資料。
- **沒有雙緩衝**：所有繪圖直接寫入可見的 framebuffer，可能看到撕裂或閃爍。
- **`drawCircle` 的半徑上限約 181**：`r * r` 必須能用正的 16-bit 整數表示；`182² = 33124` 已經溢位。
- **`drawLine` 的端點行為**：部分邊界情況（例如 `x2` 正好是 16 的倍數）可能少畫一個像素，建議用測試補強。
- **只有黑白**：`setColor` 只接受 `true`（黑）與 `false`（白）。

---

### 6.6 Output：文字模式終端機

`Output` 把 512×256 的像素螢幕抽象成 **23 列 × 64 行**的文字終端機。每個字元佔 8×11 像素的格子，其中字形是 5×7 點陣，其餘是字元間距與行距。

#### 6.6.1 文字網格

| 參數 | 值 |
|------|-----|
| 文字列數 | 23（0–22） |
| 每列字元數 | 64（0–63） |
| 每列像素高 | 11 |
| 每字元像素寬 | 8 |
| 每列 word 數 | 32 |
| 螢幕基底 | 16384 |

一個字元的記憶體起點：

```text
address = cursor_y × 32 × 11 + cursor_x ÷ 2
        = cursor_y × 352 + cursor_x ÷ 2
```

為什麼 `cursor_x ÷ 2`？因為一個 word 有 16 個 bit，而一個字元只用到 8 個 bit，所以**兩個文字字元共用一個 word**：

```text
word:  [ high byte ][ low byte ]
         奇數行字元    偶數行字元
```

#### 6.6.2 字型：`charMaps`

`Output.initMap()` 建立一個長度 127 的陣列，索引是 ASCII 碼，值是長度 11 的位元圖陣列：

```jack
let charMaps = Array.new(127);

do Output.create(65, 12,30,51,51,63,51,51,51,51,0,0); // A
```

`Output.create(index, a, b, ..., k)` 會配置一個 11 個 word 的陣列，把 11 列點陣存進去。每個 word 只使用低 5 位（bit 0–4），對應 5 個水平像素。

ASCII 0 的字型是一個實心黑方塊，用來顯示不可列印字元。`getMap(c)` 會把 `c < 32` 或 `c > 126` 的字元都對應到這個黑方塊。

#### 6.6.3 `printChar(c)`

```jack
function void printChar(char c) {
    var Array map;
    var int address, mask, bitmap, i;

    let map = Output.getMap(c);
    let address = (cursor_y * 32 * 11) + (cursor_x / 2);
    let mask = cursor_x & 1;

    let i = 0;
    while (i < 11) {
        let bitmap = map[i];
        if (mask = 1) {
            let bitmap = bitmap * 256;   // 移到高 8 位
        }
        let screen[address] = screen[address] & charMasks[mask] | bitmap;
        let address = address + 32;      // 下一列像素
        let i = i + 1;
    }

    if (cursor_x = 63) {
        do Output.println();
    } else {
        let cursor_x = cursor_x + 1;
    }
}
```

運作方式：

1. 取得字元的 11 列點陣。
2. 算出字元左上角對應的螢幕 word。
3. `mask = cursor_x & 1` 判斷字元在 word 的低半（偶數行）或高半（奇數行）。
4. 奇數行時把點陣左移 8 位（`bitmap * 256`）。
5. 用遮罩清除目標半個 word，再用 OR 寫入點陣。
6. 游標前進一格；若已到第 63 行，換行。

> **注意**：此實作的 `charMasks[0]` 與 `charMasks[1]` 都是 255。對「由左至右、依序輸出」而言可以運作；但若重新繪製左半字元，可能會清掉右半字元。若要支援任意覆寫，`charMasks[0]` 應保留高 8 位（例如 `-256`）。

#### 6.6.4 游標、換行與捲動

```jack
function void println() {
    let cursor_x = 0;
    if (cursor_y < 22) {
        let cursor_y = cursor_y + 1;
    } else {
        do Output.scroll();
    }
}
```

- `println()`：移到下一列開頭；若已在最後一列（22），呼叫 `scroll()`。
- `backSpace()`：游標後退一格；若在行首，跳到上一列行尾。
- `moveCursor(i, j)`：把游標設到第 `i` 列第 `j` 行。

**本專案的 `scroll()` 只把游標重設到 (0, 0)，並沒有真正把畫面內容往上搬。** 因此文字到達最後一列後，新字元會從左上角開始覆蓋，而不是向上捲動。真正的文字終端機需要把第 1–22 列的像素複製到第 0–21 列，並清除最後一列。

#### 6.6.5 `printString` 與 `printInt`

```jack
function void printString(String s) {
    var int i;
    let i = 0;
    while (i < s.length()) {
        do Output.printChar(s.charAt(i));
        let i = i + 1;
    }
}

function void printInt(int i) {
    var String s;
    let s = String.new(10);
    do s.setInt(i);
    do Output.printString(s);
    do s.dispose();
}
```

`printInt` 展示了一個典型的 OS 內部合作：`String` 負責數字轉字串，`Output` 負責逐字元顯示，最後 `dispose` 把臨時字串還給 heap。

---

### 6.7 Keyboard：輪詢式輸入

Hack 的鍵盤只有一個記憶體映射暫存器：`RAM[24576]`。

| 位址 | 功能 |
|------|------|
| 24576 | 目前按下的鍵的鍵碼；沒有按鍵時為 0 |

`Keyboard.init()` 只是設定 `keyboard = 24576`，之後 `keyboard[0]` 就等於 `RAM[24576]`。

#### 6.7.1 鍵碼

| 鍵碼 | 意義 |
|------|------|
| 0 | 沒有按鍵 |
| 32–126 | 標準 ASCII（空白到 `~`） |
| 128 | New line |
| 129 | Backspace |
| 130–133 | 左、上、右、下方向鍵 |
| 134–139 | Home、End、Page Up、Page Down、Insert、Delete |
| 140 | ESC |
| 141–152 | F1–F12 |

#### 6.7.2 `keyPressed()`：非阻塞讀取

```jack
function char keyPressed() {
    return keyboard[0];
}
```

這個函式立即回傳：有按鍵就回傳鍵碼，沒有就回傳 0。它不會等待。

#### 6.7.3 `readChar()`：阻塞等待

```jack
function char readChar() {
    var char key;

    while (Keyboard.keyPressed() = 0) {}   // 等待按下
    let key = Keyboard.keyPressed();       // 記錄鍵碼
    while (~(Keyboard.keyPressed() = 0)) {} // 等待放開
    do Output.printChar(key);               // 回顯
    return key;
}
```

這是典型的**忙碌等待（busy-waiting）**：

1. 空迴圈輪詢，直到有鍵按下。
2. 讀取鍵碼。
3. 再輪詢，直到按鍵放開，確保一次按鍵只產生一個字元。
4. 把字元回顯到螢幕。
5. 回傳鍵碼。

#### 6.7.4 `readLine()` 與 `readInt()`

```jack
function String readLine(String message) {
    var String line;
    var char c;

    do Output.printString(message);
    let line = String.new(50);          // 最大長度 50
    let c = Keyboard.readChar();

    while (~(c = String.newLine())) {
        if (c = String.backSpace()) {
            do line.eraseLastChar();
        } else {
            do line.appendChar(c);
        }
        let c = Keyboard.readChar();
    }

    return line;
}
```

`readLine` 是一個簡單的行編輯器：

- 印出提示訊息。
- 建立最大長度 50 的字串。
- 逐字元讀取，直到收到 newline（128）。
- 收到 backspace（129）時刪除字串最後一個字元。
- 其他字元追加到字串。

`readInt` 則先讀一行，再用 `String.intValue()` 解析成整數。

> **注意**：`readChar` 會把所有鍵都交給 `Output.printChar` 回顯，包括 newline 與 backspace。由於 `Output.getMap` 會把 128／129 這類不可列印字元對應成黑方塊，畫面會出現黑方塊，而不是換行或擦除字元。要得到正確的終端機行為，應在 `Output.printChar` 中特別處理 128／129（見[第 10.4 節](#104-outputprintchar-對-newlinebackspace-的處理)），或在 `readLine` 中自行處理換行與退格的畫面效果。

#### 6.7.5 已知限制

- **輪詢而非中斷**：等待按鍵時 CPU 一直在空轉。
- **沒有按鍵佇列**：快速輸入可能遺失按鍵。
- **沒有修飾鍵**：Shift、Ctrl、Alt 的組合狀態不存在。
- **`readLine` 長度固定 50**：超過的部分會被 `appendChar` 靜默丟棄。

---

### 6.8 Sys：啟動、停機與系統服務

`Sys` 是 OS 的入口與系統控制模組。

#### 6.8.1 `init()`

```jack
function void init() {
    do Memory.init();
    do Math.init();
    do Screen.init();
    do Output.init();
    do Keyboard.init();
    do Main.main();
    do Sys.halt();
}
```

這是官方建議的順序：先初始化最底層的 `Memory`，再依賴它建立其他模組，最後執行使用者程式。

#### 6.8.2 `halt()`

```jack
function void halt() {
    while (true) {}
    return;
}
```

Hack 沒有 `HLT` 指令，也沒有電源管理。`while(true){}` 會讓 CPU 永遠執行一個空迴圈，達到「停機」的效果。

#### 6.8.3 `wait(duration)`

```jack
function void wait(int duration) {
    var int i, j;
    let i = 0;
    while (i < duration) {
        let j = 0;
        while (j < 200) {
            let j = j + 1;
        }
        let i = i + 1;
    }
}
```

用兩層空迴圈消耗 CPU 時脈，模擬約 `duration` 毫秒的延遲。實際時間取決於模擬器速度與硬體時脈，並非精確計時。

#### 6.8.4 `error(errorCode)`

```jack
function void error(int errorCode) {
    do Output.printString("Err");
    do Output.printInt(errorCode);
    do Sys.halt();
}
```

在螢幕上印出 `Err<errorCode>`，然後停機。這是沒有除錯器時最基本的錯誤診斷方式。

---

## 7. 貫穿整個 OS 的設計原則

### 7.1 分層抽象

每一層只依賴下一層：

```text
應用程式 → Output/String/Screen/Keyboard → Array/Math → Memory → RAM
```

應用程式不需要知道螢幕位址、鍵盤位址或 heap 結構。抽象邊界由類別 API 定義。

### 7.2 記憶體映射 I/O

螢幕與鍵盤不是透過特殊 I/O 指令存取，而是普通 RAM 位址。OS 利用 `Array` 的指標算術，把「位址」包裝成「陣列基底」，讓 `screen[address]` 直接對應硬體。

### 7.3 用軟體補足硬體

Hack 沒有乘除法、沒有浮點數、沒有中斷。OS 用移位加法實作乘法、用遞迴長除法實作除法、用二進位逼近實作平方根、用輪詢取代中斷。這種「在簡單硬體上建構高階抽象」正是 Nand2Tetris 的核心精神。

### 7.4 明確的資源管理

Jack 沒有垃圾回收。`Array.dispose`、`String.dispose`、`Memory.deAlloc` 都要由程式設計師明確呼叫。忘記釋放就會造成記憶體洩漏；重複釋放或釋放錯誤指標則會破壞 free list。

### 7.5 單執行緒與輪詢

Jack OS 沒有排程器、沒有執行緒、沒有中斷。所有等待都是忙碌輪詢（`while (keyPressed() = 0) {}`、`Sys.wait` 的空迴圈）。這讓系統行為完全確定，但也浪費 CPU。

### 7.6 固定大小與簡單資料結構

- `String` 固定容量，不會動態擴張。
- `Array` 沒有長度與邊界檢查。
- `Memory` 使用單向鏈結串列，沒有平衡樹或 buddy system。
- `Output` 使用固定 5×7 點陣字型。

這些選擇換來程式碼簡短、容易理解，代價是功能與強健性有限。

### 7.7 效能最佳化

- **水平線整 word 填充**：一次寫 16 個像素，而不是呼叫 16 次 `drawPixel`。
- **Bresenham**：只用整數加減與比較畫斜線。
- **查表**：`Math` 預先建立 2 的冪次表，避免重複計算。
- **點陣字型**：每個字元只存 11 個 word，顯示時直接位元操作。

### 7.8 沒有保護、沒有特權

OS 與應用程式共用同一個位址空間，沒有 MMU、沒有 system call trap、沒有權限檢查。一個錯誤的指標就可能覆寫 OS 的資料或螢幕記憶體。這是教學平台的刻意簡化。

---

## 8. 執行範例：一個 OS 呼叫如何穿越各層

以 `Output.printInt(123)` 為例，可以看到多個模組如何合作：

```text
Output.printInt(123)
  │
  ├─ String.new(10)
  │    ├─ Memory.alloc(3)                 // String 物件本身（buffer、buffer_len、str_len）
  │    └─ Array.new(10)
  │         └─ Memory.alloc(10)           // 從 heap 取得字元緩衝區
  │
  ├─ String.setInt(123)
  │    ├─ Math.divide(123, 10)           // 取商
  │    ├─ Math.multiply(q, 10)           // 取餘數
  │    └─ String.appendChar('1','2','3')
  │
  ├─ Output.printString("123")
  │    └─ Output.printChar('1')
  │         ├─ Output.getMap('1')        // 取得 11 列點陣
  │         ├─ screen[address] 位元運算  // 寫入 framebuffer
  │         └─ cursor_x++
  │
  └─ String.dispose()
       └─ Array.dispose()
            └─ Memory.deAlloc(buffer)    // 還給 free list
```

另一個例子是 `Screen.drawCircle(cx, cy, r)`：

```text
Screen.drawCircle
  ├─ Math.multiply(r, r)                 // r²
  ├─ 對 dy = -r .. r：
  │    ├─ Math.multiply(dy, dy)          // dy²
  │    ├─ Math.sqrt(r² - dy²)            // 水平半寬
  │    └─ Screen.drawHorizontalLine(...)
  │         ├─ 頭尾：drawPixel
  │         └─ 中間：screen[word] = cur_colour
  └─ 完成
```

這兩個例子說明了 OS 的運作本質：**高階 API 只是把工作分解給更底層的模組，最後由少數幾個函式直接操作記憶體映射硬體。**

---

## 9. 測試與建置

### 9.1 建置流程

Jack OS 不是獨立的執行檔，必須和應用程式一起編譯：

1. 用 **JackCompiler** 把 `src/*.jack` 與應用程式的 `Main.jack` 編譯成 `.vm`。
2. 用 **VMTranslator** 把 `.vm` 翻譯成 `.asm`。
3. 用 **Assembler** 把 `.asm` 組譯成機器碼。
4. 在 **CPU Emulator** 或 **VM Emulator** 中載入執行。

如果使用課程提供的 VM Emulator，它內建了一份 OS 實作；若要測試自己的 OS，必須把自製的 `.vm` 檔和應用程式放在同一個資料夾，讓 VM Emulator 優先載入自製版本。

### 9.2 測試資料夾

原始專案為每個模組準備了測試：

| 測試 | 重點 |
|------|------|
| `ArrayTest` | 建立、寫入、讀取、釋放陣列 |
| `MathTest` | 乘除、平方根、邊界值、溢位 |
| `MemoryTest` | 反覆 alloc／deAlloc，檢查 free list 與資料完整性 |
| `ScreenTest` | 畫線、矩形、圓，通常以視覺比對 |
| `OutputTest` | 字元、字串、整數輸出與游標 |
| `StringTest` | append、erase、intValue／setInt 互逆 |
| `KeyboardTest` | 手動按鍵、readLine、readInt |
| `SysTest` | 初始化、halt、error |

`ScreenTest`、`KeyboardTest` 這類測試很難完全自動化，通常需要人工觀察畫面或手動輸入。

---

## 10. 已知限制與實作差異

這一節整理本專案程式碼與官方規格／教材之間的差異，以及使用時需要注意的地方。

### 10.1 `Sys.init()` 的初始化順序

**問題**：`src/Sys.jack` 的順序是：

```text
Math.init → Output.init → Screen.init → Keyboard.init → Memory.init
```

但 `Math.init()` 會呼叫 `Array.new()`，`Output.init()` 也會呼叫 `Array.new()`；這些都會進入 `Memory.alloc()`。此時 `Memory.init()` 尚未執行，free list 還沒有建立，配置結果不正確。

**修正**：把 `Memory.init()` 移到最前面，採用官方順序：

```jack
do Memory.init();
do Math.init();
do Screen.init();
do Output.init();
do Keyboard.init();
do Main.main();
do Sys.halt();
```

### 10.2 `Screen.jack` 的位元方向

**問題**：`src/Screen.jack` 使用：

```jack
let mask = Math.two_to_the(15 - (x & 15));
```

但依 Hack 規格，word 的 **bit 0（LSB）對應最左像素**，正確寫法是：

```jack
let mask = Math.two_to_the(x & 15);
```

目前的寫法會讓圖形水平鏡像。同專案的 `ScreenTest/Screen.vm` 仍使用 `x mod 16`，可作為官方行為的對照。

### 10.3 `Output.scroll()` 未實作

`scroll()` 只把游標設回 `(0, 0)`，並沒有把畫面內容往上搬。文字到達第 22 列後會覆蓋第一列，而不是捲動。若要完整實作，需要：

1. 把第 1–22 列的螢幕 word 複製到第 0–21 列。
2. 把最後一列清為白色。

### 10.4 `Output.printChar` 對 newline／backspace 的處理

`printChar` 沒有特別處理 128（newline）與 129（backspace），兩者都會被 `getMap` 對應成黑方塊。`Keyboard.readLine` 因此會在畫面上留下黑方塊，而不是換行或擦除。建議在 `printChar` 開頭加入：

```jack
if (c = String.newLine()) {
    do Output.println();
    return;
}
if (c = String.backSpace()) {
    do Output.backSpace();
    return;
}
```

### 10.5 `Memory.alloc` 的失敗回傳值

若找不到足夠大的區塊，`alloc` 會回傳 `1`（`null + 1`），而不是 `null`。呼叫端應避免依賴這個行為；更安全的做法是讓 `alloc` 在失敗時回傳 `null`，並讓 `Array.new` 檢查。

### 10.6 `Math.divide` 的邊界情況

- 除以 0 會無限遞迴。
- `y + y` 對大於 16383 的 `y` 會溢位。
- `2*q*y` 可能溢位。

若需要更強健的版本，應加入 `y = 0` 檢查與 `y < 0` 的溢位檢查。

### 10.7 `Screen` 的邊界與效能

- 沒有裁剪：超出 512×256 的座標會寫到螢幕記憶體之外。
- `drawCircle` 的半徑上限約 181。
- 水平線在 `x2` 為 16 的倍數時，右端點可能少畫一個像素。
- 所有繪圖直接寫 framebuffer，沒有雙緩衝。

### 10.8 `Keyboard` 的輸入模型

- 忙碌輪詢，沒有中斷。
- 沒有按鍵佇列，快速輸入可能遺失。
- 沒有修飾鍵（Shift、Ctrl、Alt）。
- `readLine` 最大長度固定 50。

### 10.9 不是完整作業系統

Jack OS 刻意省略了真實 OS 的許多功能：

- 檔案系統
- 多工與排程
- 虛擬記憶體與記憶體保護
- 中斷處理
- 網路
- 使用者權限

這些不是實作缺陷，而是教學平台的範圍限制。Nand2Tetris 的目標是讓學生在一個學期內從邏輯閘一路建構到高階語言與 OS，因此每個部分都必須保持可理解。

---

## 11. 專案結構

```text
nand2tetris-os/
├── README.md                 ← 本文件
└── src/
    ├── Array.jack            ← 陣列型別
    ├── Keyboard.jack         ← 鍵盤輸入
    ├── Math.jack             ← 數學函式庫
    ├── Memory.jack           ← heap 配置器
    ├── Output.jack           ← 文字輸出
    ├── Screen.jack           ← 圖形輸出
    ├── String.jack           ← 字串型別
    └── Sys.jack              ← 系統啟動與控制
```

原始專案另包含各模組的測試資料夾（`ArrayTest`、`MathTest`、`MemoryTest`、`OutputTest`、`ScreenTest`、`StringTest`、`KeyboardTest`、`SysTest`），以及編譯後的 `.vm` 檔。

---

## 12. 參考資料

1. **Nand2Tetris 官方網站**  
   <https://www.nand2tetris.org/>

2. **Chapter 12 投影片：Operating System**  
   <https://drive.google.com/file/d/137PiYjt4CAZ3ROWiD0DJ8XMUbMM0_VHR/view>

3. **參考程式碼：ccc115a/co — nand2tetris/12**  
   <https://github.com/ccc115a/co/tree/main/nand2tetris/12>

4. **The Elements of Computing Systems, 2nd Edition**  
   Noam Nisan & Shimon Schocken, MIT Press.

5. **Jack OS API 規格**  
   見 nand2tetris 課程的 `projects/12` 目錄與各類別的 `.jack` 骨架檔。

---

> 本 README 的目標是「讀懂設計，而不只是背 API」。若要把這份 OS 真正跑起來，建議先修正[第 10 節](#10-已知限制與實作差異)的初始化順序與螢幕位元方向，再用各模組的測試資料夾逐一驗證。
