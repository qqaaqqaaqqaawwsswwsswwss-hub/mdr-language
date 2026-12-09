# MDR Language — AI Programming Guide

> **Purpose:** This file teaches any AI assistant (ChatGPT, Claude, Gemini, Copilot, Cursor, …) to write **correct, runnable MDR code** with zero prior knowledge.
>
> **Version:** MDR 6.0 · **Language of identifiers:** Arabic or English (both work)
> **Paste this entire file into the AI's context, then ask it to write MDR code.**

---

## 0. One-paragraph summary

MDR is a real, interpreted programming language designed for Arabic speakers. Source files use the `.mdr` extension and are plain UTF-8 text. Syntax is statement-based, brace-delimited, with `let` for variables and `fn` for functions. It supports Arabic identifiers (`المجموع`, `احسب`), Arabic-Indic digits (`٠١٢٣٤٥٦٧٨٩`), integers, floats, strings, booleans, lists, maps, a `match` expression, `for … from … to`, and a built-in in-memory SQL engine (`db_open`, `db_exec`, `db_query`, `db_close`). There is **no `import`**, **no classes**, **no user-defined generics**. Everything you need is in this document.

---

## 1. Hard rules — read before writing any code

| # | Rule | Why |
|---|------|-----|
| 1 | Use `let name = value` to define a variable. Never bare `name = value` at the top level. | Bare assignment is treated as re-assignment of an existing variable. |
| 2 | Every block `{ … }` must be closed. Statements do not need `;` (optional). | Parse errors otherwise. |
| 3 | Function parameters may have **default values**: `fn f(a, b = 10)`. Required params must come first. | Keeps call sites short. |
| 4 | `return` inside a function returns `nil` if no value is given. | — |
| 5 | Strings use `"…"` or `'…'`. Escape with `\\`. Multiline strings are **not** supported — use `print` several times. | — |
| 6 | There is **no `import`, `class`, `new`, `try/catch`, or `async`**. | Unsupported — the parser will reject them. |
| 7 | There is **no `input()` requirement** — but if you use it, the program pauses and waits for the user. | Interactive programs work. |
| 8 | Print numbers with `str(x)` when concatenating, or pass them as separate arguments to `print`. | `print` joins arguments with a space. |
| 9 | Division `/` returns a float when the result is not an integer. Use `int(x)` to truncate. | — |
| 10 | Prefer `for x in list` or `for i from 1 to n` over manual `while` counters. | Less error-prone. |
| 11 | Comments: `// line` or `# line` or `/* block */`. | All three work. |
| 12 | Output goes to **stdout** via `print(...)`. There is no return-value display. | The only observable output is `print`. |

---

## 2. Lexical structure

```
KEYWORDS   let fn if else while return pure when par true false
           requires ensures invariant include match for in from to
           break continue type struct enum throw do const
           and or not nil step

LITERALS   42         integer
           3.14       float
           "نص"       string
           true false boolean
           nil        null

DIGITS     0-9 and ٠-٩ are equivalent  (٥ == 5)

IDENTIFIERS  letters (any script), digits, underscore
             must start with a letter or underscore
             NO minimum length, Arabic is fully supported

COMMENTS    // …   # …   /* … */
```

---

## 3. Operators (highest to lowest precedence)

| Precedence | Operators | Notes |
|---|---|---|
| 1 (highest) | `()` `[]` `.` | call, index, member |
| 2 | `**` | power, right-assoc |
| 3 | `*` `/` `%` | |
| 4 | `+` `-` | `+` concatenates strings |
| 5 | `<` `>` `<=` `>=` | |
| 6 | `==` `!=` | loose equality |
| 7 | `&&` `and` | logical and |
| 8 | `\|\|` `or` | logical or |
| 9 (lowest) | `=` `+=` `-=` `*=` `/=` `%=` | assignment (statement only) |

Unary: `-x`, `!x`, `not x`
Postfix: `x++`, `x--`

---

## 4. Statements

### 4.1 Variables

```mdr
let س = 5
let اسم = "علي"
let قائمة = [1, 2, 3]
let خريطة = {"اسم": "سارة", "عمر": 30}
let نعم = true
let لا_شيء = nil
```

Re-assignment (variable must already exist):

```mdr
س = س + 1
س += 1        // same
س -= 1
س *= 2
س /= 2
س++
س--
```

### 4.2 Conditionals

```mdr
if س > 10 {
  print("كبير")
} else if س > 5 {
  print("متوسط")
} else {
  print("صغير")
}
```

`if` can also be used as an **expression**:

```mdr
let نتيحة = if س > 0 { "موجب" } else { "سالب" }
```

### 4.3 Loops

```mdr
// while
let i = 0
while i < 5 {
  print(i)
  i += 1
}

// for over a list
for x in [1, 2, 3] {
  print(x)
}

// for over a range (inclusive)
for i from 1 to 5 {
  print(i)
}

// with step
for i from 0 to 10 step 2 {
  print(i)     // 0 2 4 6 8 10
}

// descending
for i from 3 to 1 step -1 {
  print(i)     // 3 2 1
}

// break / continue
while true {
  if شرط {
    break
  }
  continue
}

// do-while
do {
  print("مرة على الأقل")
} while false
```

### 4.4 Functions

```mdr
// simple
fn جمع(a, b) {
  return a + b
}

// default parameters
fn تحية(اسم, لقب = "المهندس") {
  return "أهلاً " + لقب + " " + اسم
}
print(تحية("علي"))           // أهلاً المهندس علي
print(تحية("سارة", "الدكتورة"))  // أهلاً الدكتورة سارة

// type annotations (optional, checked but not enforced at runtime)
fn مربع(ن: Int) -> Int {
  return ن * ن
}

// effects (optional, for purity tracking)
fn اطبع(x) |io| {
  print(x)
}

// recursion works
fn fac(n) {
  if n <= 1 {
    return 1
  }
  return n * fac(n - 1)
}
```

### 4.5 match

```mdr
match درجة {
  100 => { print("ممتاز") }
  90  => { print("جيد جداً") }
  else => { print("آخر") }
}
```

Case bodies must be blocks `{ … }`. `else` is the wildcard.

### 4.6 throw / do

```mdr
if خطأ {
  throw "رسالة الخطأ"
}

do {
  print("مرة واحدة على الأقل")
} while شرط
```

---

## 5. Built-in functions — the complete list

### Core

| Function | Signature | Returns | Example |
|---|---|---|---|
| `print` | `print(...args)` | nil | `print("x =", 5)` → `x = 5` |
| `len` | `len(x)` | int | `len([1,2,3])` → `3` |
| `str` | `str(x)` | string | `str(42)` → `"42"` |
| `int` | `int(x)` | int | `int(3.9)` → `3` |
| `float` | `float(x)` | float | `float("3.5")` → `3.5` |
| `type` | `type(x)` | string | `type(5)` → `"int"` |
| `input` | `input(prompt?)` | string/int | pauses, waits for user |

### Math

| Function | Signature | Example |
|---|---|---|
| `abs` | `abs(x)` | `abs(-5)` → `5` |
| `min` | `min(a,b,…)` or `min(list)` | `min(3,1,2)` → `1` |
| `max` | `max(a,b,…)` or `max(list)` | `max([1,9,3])` → `9` |
| `round` | `round(x)` | `round(3.6)` → `4` |
| `floor` | `floor(x)` | `floor(3.9)` → `3` |
| `ceil` | `ceil(x)` | `ceil(3.1)` → `4` |
| `sqrt` | `sqrt(x)` | `sqrt(16)` → `4` |
| `pow` | `pow(a,b)` | `pow(2,10)` → `1024` |

### Randomness (deterministic when a seed is given)

| Function | Signature | Example |
|---|---|---|
| `random` | `random(lo, hi)` | `random(1,100)` → int in [1,100] |

### Strings

| Function | Signature | Example |
|---|---|---|
| `upper` | `upper(s)` | `upper("abc")` → `"ABC"` |
| `lower` | `lower(s)` | `lower("ABC")` → `"abc"` |
| `trim` | `trim(s)` | `trim("  x  ")` → `"x"` |
| `split` | `split(s, sep)` | `split("a,b", ",")` → `["a","b"]` |
| `join` | `join(list, sep)` | `join(["a","b"], "-")` → `"a-b"` |
| `contains` | `contains(s, sub)` | `contains("hello","ell")` → `true` |
| `repeat` | `repeat(s, n)` | `repeat("ab",3)` → `"ababab"` |

### Lists

| Function | Signature | Example |
|---|---|---|
| `push` | `push(list, x)` | adds `x` at the end |
| `pop` | `pop(list)` | removes and returns last |
| `sort` | `sort(list)` | returns a **new sorted list** |
| `reverse` | `reverse(list)` | returns a **new reversed list** |
| `sum` | `sum(list)` | `sum([1,2,3])` → `6` |
| `contains` | `contains(list, x)` | membership test |

Indexing: `list[0]`, `list[-1]` (last), assignment: `list[0] = 5`.

### Maps

| Function | Signature | Example |
|---|---|---|
| `keys` | `keys(map)` | `["a","b"]` |
| `values` | `values(map)` | `[1,2]` |
| `has` | `has(map, key)` | `true` / `false` |

Access: `map["key"]`, assignment: `map["key"] = 99`.

### Time

| Function | Signature | Example |
|---|---|---|
| `time` / `now` | `time()` | milliseconds since epoch |
| `sleep` | `sleep(ms)` | no-op in browser sandbox |

---

## 6. Database (SQLite-like, in-memory)

Four functions. Everything runs in RAM; no file is created.

```mdr
let db = db_open(":memory:")

// CREATE
db_exec(db, "CREATE TABLE مهام (id INTEGER PRIMARY KEY, عنوان TEXT, منجز INTEGER, أولوية INTEGER)")

// INSERT — always use ? placeholders
db_exec(db, "INSERT INTO مهام (عنوان, منجز, أولوية) VALUES (?, ?, ?)", ["كتابة الكود", 1, 3])
db_exec(db, "INSERT INTO مهام (عنوان, منجز, أولوية) VALUES (?, ?, ?)", ["اختبار", 0, 2])

// SELECT
let الكل = db_query(db, "SELECT id, عنوان, منجز FROM مهام ORDER BY id")
for م in الكل {
  print(م["id"], "—", م["عنوان"])
}

// COUNT
let ن = db_query(db, "SELECT COUNT(*) AS عدد FROM مهام WHERE منجز = 1")
print("منجزة:", ن[0]["عدد"])

// UPDATE — literals or ? both work
db_exec(db, "UPDATE مهام SET منجز = 1 WHERE عنوان = ?", ["اختبار"])

// DELETE
db_exec(db, "DELETE FROM مهام WHERE id = ?", [3])

// DROP
db_exec(db, "DROP TABLE مهام")

db_close(db)
```

### SQL support matrix

| Feature | Supported |
|---|---|
| `CREATE TABLE … (col TYPE [PRIMARY KEY] [AUTOINCREMENT])` | ✅ |
| `INSERT INTO t (cols) VALUES (?, ?, …)` | ✅ |
| `SELECT cols \| * \| COUNT(*) [AS alias] FROM t` | ✅ |
| `WHERE col op ?` with `= != <> > < >= <= LIKE`, joined by `AND` | ✅ |
| `ORDER BY col [ASC\|DESC]` | ✅ |
| `LIMIT n` | ✅ |
| `UPDATE t SET col = value [WHERE …]` | ✅ |
| `DELETE FROM t [WHERE …]` | ✅ |
| `DROP TABLE [IF EXISTS] t` | ✅ |
| `JOIN`, sub-queries, `GROUP BY`, `HAVING`, `UNION` | ❌ not supported |
| `INSERT … SELECT`, transactions | ❌ not supported |

Row values are plain objects: `row["colname"]`.

---

## 7. Worked examples

### Example A — Hello world

```mdr
print("مرحبا بالعالم!")
```

**Output**
```
مرحبا بالعالم!
```

### Example B — FizzBuzz

```mdr
for i from 1 to 20 {
  if i % 15 == 0 {
    print("FizzBuzz")
  } else if i % 3 == 0 {
    print("Fizz")
  } else if i % 5 == 0 {
    print("Buzz")
  } else {
    print(i)
  }
}
```

### Example C — Fibonacci

```mdr
fn fib(n) {
  if n <= 1 {
    return n
  }
  return fib(n - 1) + fib(n - 2)
}

for i from 0 to 10 {
  print("fib(" + str(i) + ") =", fib(i))
}
```

### Example D — Words in a sentence

```mdr
let جملة = "البرمجة بالعربية ممكنة"
let كلمات = split(جملة, " ")
print("عدد الكلمات:", len(كلمات))
for ك in كلمات {
  print("  •", ك, "(" + str(len(ك)) + " حرفاً)")
}
```

### Example E — Interactive guessing game

```mdr
print("فكّرت برقم بين 1 و 100")
let السري = random(1, 100)
let المحاولات = 0

while المحاولات < 7 {
  المحاولات += 1
  let تخمين = int(input("تخمينك: "))
  if تخمين == السري {
    print("🎉 أصبت في", المحاولات, "محاولات!")
    المحاولات = 7
  } else if تخمين < السري {
    print("⬆️ أكبر")
  } else {
    print("⬇️ أصغر")
  }
}
```

### Example F — Task manager (full app)

```mdr
print("📋 مهامي")

let db = db_open(":memory:")
db_exec(db, "CREATE TABLE مهام (id INTEGER PRIMARY KEY, عنوان TEXT, منجز INTEGER)")

db_exec(db, "INSERT INTO مهام (عنوان, منجز) VALUES (?, ?)", ["كتابة", 1])
db_exec(db, "INSERT INTO مهام (عنوان, منجز) VALUES (?, ?)", ["اختبار", 1])
db_exec(db, "INSERT INTO مهام (عنوان, منجز) VALUES (?, ?)", ["نشر", 0])

let الكل = db_query(db, "SELECT id, عنوان, منجز FROM مهام ORDER BY id")
print("═══ المهام ═══")
for م in الكل {
  let علامة = "⬜"
  if م["منجز"] == 1 {
    علامة = "✅"
  }
  print(" ", علامة, م["id"], "—", م["عنوان"])
}

let م_ن = db_query(db, "SELECT COUNT(*) AS ن FROM مهام WHERE منجز = 1")
let ك_ن = db_query(db, "SELECT COUNT(*) AS ن FROM مهام")
let نسبة = int((م_ن[0]["ن"] * 100) / ك_ن[0]["ن"])
print("النسبة:", نسبة, "%")

db_close(db)
```

### Example G — Match on values

```mdr
fn تصنيف(درجة) {
  match درجة {
    100 => {
      return "ممتاز"
    }
    90 => {
      return "جيد جداً"
    }
    else => {
      return "آخر"
    }
  }
}
print(تصنيف(100))   // ممتاز
print(تصنيف(75))    // آخر
```

---

## 8. Common mistakes the AI makes — avoid these

| ❌ Wrong | ✅ Correct | Reason |
|---|---|---|
| `x = 5` at top level | `let x = 5` | assignment requires an existing variable |
| `print "hello"` | `print("hello")` | calls need parentheses |
| `if (x > 0) { }` | `if x > 0 { }` | parentheses are optional but not part of the grammar as a group |
| `for (let i = 0; i < 10; i++)` | `for i from 0 to 9` | C-style `for` does not exist |
| `function f() {}` | `fn f() {}` | `function` is not a keyword |
| `def f():` | `fn f() {}` | Python syntax is rejected |
| `console.log(x)` | `print(x)` | JS is rejected |
| `import math` | — | no imports |
| `print(len "abc")` | `print(len("abc"))` | calls need parentheses |
| `return` outside a `fn` | — | only valid inside a function |
| `match x { 1: ... }` | `match x { 1 => { … } }` | `=>` and braces, not `:` |
| `x = input()` then arithmetic on a string | `x = int(input())` | `input` returns a string unless the value parses as a number |
| `db_exec(db, "INSERT … VALUES (?, ?)", 1, 2)` | `db_exec(db, "INSERT … VALUES (?, ?)", [1, 2])` | params must be a **list** |
| `db_query(db, "SELECT *")` | `db_query(db, "SELECT * FROM t")` | FROM is required |
| `COUNT(*)` without alias then `r[0][0]` | `SELECT COUNT(*) AS n` then `r[0]["n"]` | rows are accessed by column name |

---

## 9. How to run MDR code

The AI does not need a compiler — it only needs to produce source text. To run it:

1. **Browser** — open <https://qqaaqqaaqqaawwsswwsswwss-hub.github.io/mdr/studio.html> (or `MDR-Studio-standalone.html` offline), paste the code, press ▶.
2. **Android** — install `MDR-Studio-v5.1.apk` and use the built-in editor.
3. **Python (full compiler)** — `python3 mdr.py file.mdr` from the repository.
4. **Node.js** — `const MDR = require('./engine.js'); console.log(MDR.run(src).out);`

---

## 10. Grammar (EBNF, condensed)

```ebnf
program      = { statement } ;
statement    = let | assign | fn | if | while | for | do | match
             | return | break | continue | throw | par | typedef | exprStmt ;
let          = "let" IDENT [ ":" type ] [ "=" expr ] ;
assign       = expr ( "=" | "+=" | "-=" | "*=" | "/=" | "%=" ) expr ;
fn           = "fn" IDENT "(" [ param { "," param } ] ")"
               [ "->" type ] [ "|" effects "|" ] block ;
param        = IDENT [ ":" type ] [ "=" expr ] ;
if           = "if" expr block [ "else" ( if | block ) ] ;
while        = "while" expr block ;
for          = "for" IDENT ( "in" expr | "from" expr "to" expr [ "step" expr ] ) block ;
do           = "do" block [ "while" expr ] ;
match        = "match" expr "{" { pattern "=>" block } "}" ;
pattern      = expr | "else" ;
return       = "return" [ expr ] ;
block        = "{" { statement } "}" ;
type         = IDENT [ "<" type { "," type } ">" ] | "[" type "]" | "(" type ")" ;
expr         = literal | IDENT | unary | binary | call | index | member
             | list | map | tuple | if-expr | fn ;
call         = expr "(" [ expr { "," expr } ] ")" ;
index        = expr "[" expr "]" ;
member       = expr "." IDENT ;
list         = "[" [ expr { "," expr } ] "]" ;
map          = "{" [ expr ":" expr { "," expr ":" expr } ] "}" ;
```

---

## 11. Checklist before returning MDR code

- [ ] Every `let` has `= value` (or is immediately assigned).
- [ ] Every function call has parentheses, even zero-arg: `f()`, `random()`.
- [ ] `print` arguments are separated by commas, not `+`, unless you're building a string.
- [ ] `db_exec` / `db_query` parameters are a single list: `[…, …]`.
- [ ] `match` cases use `=>` and `{ }`.
- [ ] No Python/JS keywords (`def`, `function`, `console.log`, `import`, `class`).
- [ ] Every `{` has a matching `}`.
- [ ] Loop counters are incremented inside the loop.
- [ ] `return` only inside `fn`.

If your code passes this checklist, it will run on MDR 6.0.

---

## 12. Arabic / English quick reference

| Arabic | English | Example |
|---|---|---|
| متغير | variable | `let مجموع = 0` |
| دالة | function | `fn احسب(س) { … }` |
| إذا | if | `if س > 0 { … }` |
| طالما | while | `while س > 0 { … }` |
| لكل | for | `for i in [1,2,3] { … }` |
| أعد | return | `return س * 2` |
| اطبع | print | `print("نص")` |
| قائمة | list | `[1, 2, 3]` |
| خريطة | map | `{"مفتاح": "قيمة"}` |

Binary operators and built-in function names stay in English; identifiers can be Arabic.

---

*MDR Language v6.0 · MIT License · github.com/qqaaqqaaqqaawwsswwsswwss-hub/mdr-language*
