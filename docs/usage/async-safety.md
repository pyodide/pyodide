(async-safety)=

# Async safety

In native Python, code in a coroutine runs without interruption until it reaches
an `await`. Other tasks can only run at `await` points, so code between two
`await`s can safely read and update state that other tasks share.

Pyodide runs Python on the JavaScript event loop, on a single thread. When the
runtime supports [JavaScript Promise Integration
(JSPI)](https://v8.dev/blog/jspi), Pyodide uses it to let some synchronous
functions wait for a promise: they suspend the Python call stack, return control
to the JavaScript event loop, and resume when the promise settles. While the
stack is suspended, other Python tasks, timers, and JavaScript event handlers
keep running.

So in Pyodide, calling one of these functions works like a hidden `await`, even
though there is no `await` in the code:

```mermaid
sequenceDiagram
    participant A as Task A
    participant JS as JavaScript event loop
    participant B as Task B
    A->>JS: time.sleep(1) suspends the stack
    JS->>B: runs Task B
    B-->>JS: Task B reaches an await
    JS->>A: the timer fires and the stack resumes
    A->>A: continues after time.sleep()
```

## Stack switching with `run_sync`

{py:func}`~pyodide.ffi.run_sync` blocks until an awaitable is resolved and
returns its result:

```python
from pyodide.ffi import run_sync
from js import fetch

response = run_sync(fetch("data.json"))
```

## Functions that switch stacks

These functions suspend the Python call stack when stack switching is
available:

- {py:func}`~pyodide.ffi.run_sync`
- {py:func}`time.sleep`
- {py:meth}`loop.run_until_complete() <asyncio.loop.run_until_complete>`
- {py:func}`asyncio.run`
- Blocking socket and TLS operations with {ref}`Node.js sockets <node-socket>`

Without stack switching (no JSPI, or a call stack that cannot be suspended),
{py:func}`time.sleep` blocks the thread like in native Python, and the other
functions raise an error.

## Other tasks can run during the call

Because these functions suspend instead of blocking, calling one of them from a
coroutine lets other tasks run, even though the coroutine has no `await`. If the
tasks share state, updates can get lost:

```python
import asyncio
import time

balance = 100

async def withdraw(amount):
    global balance
    current = balance
    time.sleep(0.01)  # No await, but other tasks run here
    balance = current - amount

await asyncio.gather(withdraw(30), withdraw(50))
print(balance)  # 50, not 20
```

In native Python, {py:func}`time.sleep` blocks the thread, so each `withdraw()`
runs to the end before the next one starts, and the balance is `20`. In Pyodide,
both tasks read the balance before either one writes it:

```mermaid
sequenceDiagram
    participant A as withdraw(30)
    participant S as balance
    participant B as withdraw(50)
    A->>S: reads 100
    Note over A: time.sleep() suspends
    B->>S: reads 100
    Note over B: time.sleep() suspends
    A->>S: resumes and writes 70
    B->>S: resumes and writes 50
    Note over A,B: withdraw(30) is lost
```

JavaScript can also call into Python while the stack is suspended, for example
from an event handler.

If other tasks or callbacks share state with the calling code, treat each call
to these functions as an `await` point. To keep other tasks out of a section that
calls them, guard the section with an {py:class}`asyncio.Lock` that every task
acquires:

```python
lock = asyncio.Lock()

async def withdraw(amount):
    global balance
    async with lock:
        current = balance
        time.sleep(0.01)  # Other tasks run, but cannot enter this section
        balance = current - amount
```

With the lock, the balance is `20`, as in native Python.
