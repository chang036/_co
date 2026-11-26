# Jack 編譯器（nand2tetris project 10/11/12）

`jack_compiler.py` 把 `.jack` 編譯成 `.vm`，同時保留 project 9/10 需要的
token XML 與語法樹 XML 輸出，方便對照官方參考檔。

## 使用方式

在 `projects/11` 目錄下執行：

```powershell
python jack_compiler.py Average          # 編譯目錄，產生 Average/*.vm
python jack_compiler.py Seven/Main.jack  # 編譯單一檔案
python jack_compiler.py Pong -o C:\tmp\pong-vm

# 對照 project 10 的 XML
python jack_compiler.py ../10/Square --xml    # Square.xml
python jack_compiler.py ../10/Square --tokens # SquareT.xml
```

預設輸出為 `.vm`；`-o` 可指定輸出檔案或目錄。

## 檔案

| 檔案 | 說明 |
| --- | --- |
| `jack_compiler.py` | Tokenizer、SymbolTable、VMWriter、XMLCompilationEngine（ch10）、CompilationEngine（ch11）、CLI |
| `tests/vm_emulator.py` | 測試用的小型 VM emulator，OS 呼叫以 Python stub 模擬 |
| `tests/test_compiler.py` | 自動化測試 |

## 測試

```powershell
python -m unittest discover -s tests -v
```

測試內容：

1. **project 10**：所有 `.jack` 的 token XML / parse tree XML 與官方 `.xml`、`.T.xml` 逐字比較。
2. **project 11**：六個專案全部編譯成 VM，並用 emulator 實際執行：
   - `Seven` → 輸出 `7`
   - `Average` → 輸入 3 個數字，輸出平均
   - `ComplexArrays` → 五項陣列測試全部通過
   - `ConvertToBin` → 檢查 RAM[8001..8016] 的 16 個 bit
   - `Square`、`Pong` → 模擬按鍵後正常結束
3. **project 12**：`Array/Keyboard/Math/Memory/Output/Screen/String/Sys.jack` 也都能編譯。

也可以用 emulator 直接執行編譯好的 VM：

```powershell
python tests/vm_emulator.py Average --input "3`n10`n20`n30"
python tests/vm_emulator.py Pong --keys 140   # 140 = q（離開）
```

產生的 `.vm` 也可直接交給第 8 章的 VM translator 轉成 Hack assembly：

```powershell
python ../08/VM-tools/vm_translator.py Pong -o Pong.asm
```

## 程式碼產生注意事項

- `constructor`：先 `Memory.alloc(field 數量)`，再 `pop pointer 0`。
- `method`：把 `argument 0`（this）存入 `pointer 0`。
- `let a[i] = expr`：先算出目標位址並用 `pointer 1`（THAT）保存；
  `expr` 可能包含其他陣列存取而覆蓋 THAT，所以 RHS 先存到 `temp 0`，
  回存 THAT 後再寫入 `that 0`。
- `if` / `while`：條件運算完要先 `not`，因為 VM 的 `if-goto` 是「為真時跳躍」。
- `stringConstant`：展開成 `String.new` + 每個字元的 `String.appendChar`。
- `*` / `/`：呼叫 `Math.multiply` / `Math.divide`；VM 沒有乘除指令。
