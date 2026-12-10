# 💻 Nand2Tetris：從邏輯閘到現代計算機系統 (From NAND to Tetris)

這份筆記總結了在 **Nand2Tetris（計算機系統結構）** 課程中的核心學習收穫。本課程的核心價值在於打破軟硬體之間的「黑盒子」，透過**抽象化（Abstraction）**與**實作（Implementation）**的交替循環，親手從最底層的基礎邏輯閘（NAND Gate），一路往上建構出能執行高階物件導向程式與作業系統的完整電腦系統。

---

## 📑 目錄
- [架構總覽：從高階軟體到底層硬體](#架構總覽從高階軟體到底層硬體)
- [五層系統堆疊詳解](#五層系統堆疊詳解)
  - [1. 高階語言、編譯器與作業系統 (OS + Compiler)](#1-高階語言編譯器與作業系統-os--compiler)
  - [2. 虛擬機器 (VM: Virtual Machine)](#2-虛擬機器-vm-virtual-machine)
  - [3. 實體機器與指令集架構 (Machine: CPU + Memory + I/O)](#3-實體機器與指令集架構-machine-cpu--memory--io)
  - [4. 核心運算與儲存單元 (Register + Memory + ALU)](#4-核心運算與儲存單元-register--memory--alu)
  - [5. 基礎邏輯閘 (Gates)](#5-基礎邏輯閘-gates)
- [核心思維轉變](#核心思維轉變)

---

## 🏗️ 架構總覽：從高階軟體到底層硬體

這條完整的技術堆疊，解決了「人類撰寫的高階程式碼，最終如何轉化為實體電路中的高低電位訊號」這個根本問題：

```text
[ High-Level Code (.jack) + OS Libraries ]
                  │
                  ▼  (Compiler: Syntax Analysis & Code Generation)
        [ VM Bytecode (.vm) ]
                  │
                  ▼  (VM Translator: Stack & Memory Segment Mapping)
      [ Assembly Code (.asm) ]
                  │
                  ▼  (Assembler: Symbol Resolution & Binary Encoding)
       [ Machine Code (.hack) ]
                  │
                  ▼  (Hardware Platform: Hack Computer Architecture)
    [ CPU (ALU + Registers + PC) + RAM + ROM + I/O ]
                  │
                  ▼  (Sequential & Combinational Logic)
      [ Elementary Logic Gates (Built from NAND) ]
```

| 層級 | 輸入產物 | 轉換工具 / 核心機制 | 輸出產物 | 解決的核心抽象問題 |
| :--- | :--- | :--- | :--- | :--- |
| **1. 應用與 OS** | 高階語言 (`.jack`) | **Compiler** | VM 中間碼 (`.vm`) | 貼近人類思維的語法與系統服務 |
| **2. 虛擬機層** | VM 中間碼 (`.vm`) | **VM Translator** | 組合語言 (`.asm`) | 跨平台抽象、堆疊運算與函式呼叫管理 |
| **3. 系統架構層** | 組合語言 (`.asm`) | **Assembler** | 機器碼 (`.hack`) | 軟硬體介面契約 (ISA) 與記憶體映射 I/O |
| **4. 處理器架構** | 機器碼指令 | **CPU (ALU + PC + 暫存器)** | 控制訊號與資料讀寫 | 指令提取-解碼-執行循環與狀態記憶 |
| **5. 數位邏輯層** | 二進位高低電位 | **組合邏輯 & 循序邏輯閘** | 邏輯運算與位元儲存 | 將物理開關轉化為布林代數與時序電路 |

---

## 🔍 五層系統堆疊詳解

### 1. 高階語言、編譯器與作業系統 (OS + Compiler)
* **核心問題：** 人類需要貼近自然邏輯的語法來開發複雜軟體，而非直接操作硬體暫存器。
* **關鍵收穫：**
  * **語法分析（Syntax Analysis）：** 透過詞法分析（Tokenizer）與遞迴下降剖析（Recursive Descent Parsing），將純文字程式碼轉換成具備結構意義的抽象語法樹（AST / XML）。
  * **程式碼生成（Code Generation）：** 將物件導向概念（類別、方法、物件欄位記憶體配置）、陣列索引指標運算、條件判斷與迴圈結構，翻譯成標準化的 VM 中間碼。
  * **作業系統的本質：** OS 並非神祕的外部魔法，它本質上是一組用高階語言撰寫的標準函式庫（提供記憶體動態配置 `Memory.alloc`、字串處理、數學運算、螢幕繪圖與鍵盤 I/O 驅動），在編譯期與應用程式連結。

### 2. 虛擬機器 (VM: Virtual Machine)
* **核心問題：** 如何讓同一份高階程式能跨平台運作，而不必針對每種不同的 CPU 重新撰寫一次編譯器？
* **關鍵收穫：**
  * **兩階段編譯架構（Two-Tier Compilation）：** 編譯器只負責將高階語言轉成虛擬機器的中間碼（Bytecode），再由針對特定硬體設計的 VM Translator 轉成組合語言（類似 Java JVM 或 .NET CLR 的設計哲學）。
  * **堆疊機模型（Stack Machine）：** 透過虛擬的執行堆疊（Working Stack）與虛擬記憶體區段（`local`、`argument`、`this`、`that`、`static`、`temp`、`pointer`），優雅地解決了算術運算的優先級問題，並精準實作了**函式呼叫堆疊（Call Stack）**、區域變數隔離與遞迴（Recursion）機制。

### 3. 實體機器與指令集架構 (Machine: CPU + Memory + I/O)
* **核心問題：** 軟體邏輯必須透過一套明確的「契約」，才能指揮實體硬體運作。
* **關鍵收穫：**
  * **指令集架構（ISA）：** 組合語言（Assembly）與機器語言（Binary Machine Code）是軟硬體的最終交界點（A-instruction 與 C-instruction）。實作了具備兩階段掃描（Two-Pass）的組譯器（Assembler），處理標籤符號解析（Symbol Table）並輸出純 0 與 1 的執行檔。
  * **記憶體映射 I/O（Memory-Mapped I/O）：** 螢幕顯示與鍵盤輸入在硬體底層看來，只是特定位址的 RAM 讀寫操作。寫入特定記憶體區段（Screen Memory Map），螢幕像素就會亮起；讀取特定位址（Keyboard Memory Map），就能取得按鍵掃描碼。
  * **范紐曼架構（Von Neumann Architecture）：** 理解程式指令與資料如何透過匯流排（Bus），在 CPU、ROM（指令記憶體）與 RAM（資料記憶體）之間高速流動與協調。

### 4. 核心運算與儲存單元 (Register + Memory + ALU)
* **核心問題：** 電腦如何實現「計算」與「記憶」這兩大基本能力？
* **關鍵收穫：**
  * **算術邏輯單元（ALU）：** 理解加減法（透過二補數將減法化為加法）與位元邏輯運算（AND, OR, NOT）如何純粹由組合邏輯電路（Combinational Logic）即時完成。
  * **循序邏輯與時脈（Sequential Logic & Clock）：** 引入時間維度（Clock Cycle），利用資料正反器（Data Flip-Flop, DFF）鎖住當下的位元狀態，讓電路擁有了「記憶」，進而層層堆疊出 16-bit 暫存器（Register）、程式計數器（Program Counter, PC）與大容量的隨機存取記憶體（RAM）。

### 5. 基礎邏輯閘 (Gates)
* **核心問題：** 物理層面的開關（0 與 1 的高低電位），如何組成複雜的數位邏輯？
* **關鍵收穫：**
  * **功能完備性（Functional Completeness）：** 只要擁有一個最基礎的邏輯元件（**NAND 閘**），就能組合出所有的基礎邏輯閘（NOT, AND, OR, XOR），進而搭建出多工器（Mux）與解多工器（DMux）來控制資料流向。
  * **硬體描述語言（HDL）：** 學會用宣告式語言設計並模擬硬體電路，建立「硬體元件是並行運作（Parallel），而非像軟體一樣逐行執行」的底層思維。

---

## 💡 核心思維轉變

這門課最珍貴的收穫不是背誦特定語法或晶片腳位，而是掌握了**「分層抽象（Layered Abstraction）」**的系統工程能力：

> 在每一層設計時，我們只需要關注**「這層提供什麼介面（What）」**，而把**「下層如何實作（How）」**當作黑盒子；等到進入下一層時，再親手把那個黑盒子打開並實作出來。

當這五層全部貫通後，從高階程式碼到實體電路的運作邏輯便完全透明，電腦科學中再也沒有任何「黑魔法」。