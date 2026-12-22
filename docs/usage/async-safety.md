(async-safety)=

# Thread safety and stack switching

In ordinary single-threaded Python, no other Python code can run in the middle
of a synchronous function, and an asynchronous function can only be interrupted
at an `await` point. Code between two `await`s can safely read and update shared
state. When Pyodide uses stack switching, this is no longer true: a synchronous
function can suspend Python execution and let other Python code run before it
returns. Each call into Python that can suspend behaves like a thread, and so
does each {py:mod}`asyncio` task. We will call them _virtual threads_.

All virtual threads run on one real thread and are scheduled cooperatively, and
they suspend without explicit `await` points. Virtual threads work like the
greenlets of [greenlet](https://greenlet.readthedocs.io) and
[gevent](https://www.gevent.org).

Any function that is thread safe is automatically virtual thread safe, but it is
possible to make code that is virtual thread safe that is not thread safe. This
is because virtual threads only suspend when calling specific functions, so it
is possible to audit code for suspensions.

## Review of Stack switching

Pyodide runs Python on the JavaScript event loop. Many Python functions expect
to do synchronous IO, but almost all IO in a JavaScript runtime requires
asynchronous functions. To allow synchronous IO to work, Pyodide uses stack
switching. When the JavaScript runtime supports
[JavaScript Promise Integration](https://blog.pyodide.org/posts/jspi/), Pyodide
uses it to allow synchronous functions to block for completion of a promise.
They suspend Python execution and return control to the JavaScript event loop.
The event loop resumes Python execution at some point after the promise is
settled.

The following operations start a virtual thread:

- From JavaScript, call:
  * an async Python function
  * a synchronous Python function with {js:func}`~pyodide.ffi.PyCallable.callPromising`
  * {js:func}`~pyodide.runPythonAsync`.
- From Python, call:
  * {py:func}`asyncio.gather`,
  * {py:func}`asyncio.create_task`,
  * any other function that starts an asyncio task.

The following functions suspend Python execution:

- {py:func}`~pyodide.ffi.run_sync`
- {py:func}`time.sleep`
- {py:meth}`loop.run_until_complete() <asyncio.loop.run_until_complete>`
- {py:func}`asyncio.run`
- {py:meth}`asyncio.Runner.run`
- Blocking socket and TLS operations with {ref}`Node.js sockets <node-socket>`
- Any other function that calls one of these functions

Calling one of these functions works like a hidden `await`. Consider the
following example:

```python
import asyncio
import time

async def ticker():
    for i in range(3):
        print("tick", i)
        await asyncio.sleep(0.1)

async def main():
    task = asyncio.create_task(ticker())
    print("before sleep")
    time.sleep(1)  # No await, but ticker() runs here
    print("after sleep")
    await task

await main()
```

In native Python, {py:func}`time.sleep` blocks the thread, so `ticker()` cannot
start until `main()` reaches `await task`. With stack switching, `ticker()` runs
while `main()` is suspended in {py:func}`time.sleep`:

```text
# Native Python     # Pyodide with stack switching
before sleep        before sleep
after sleep         tick 0
tick 0              tick 1
tick 1              tick 2
tick 2              after sleep
```

## An example of thread unsafety

Here is an example of race conditions caused by mixing thread unsafe code with
stack switching. To exhibit thread unsafety, we start two virtual threads that
manipulate the same data.

```pyodide
pyodide.runPython(`
  import time

  balance = 100

  def withdraw(amount):
      global balance
      current = balance
      time.sleep(0.01)  # Suspends, and the other call runs here
      balance = current - amount
`);
const withdraw = pyodide.globals.get("withdraw");
await Promise.all([withdraw.callPromising(10), withdraw.callPromising(20)]);
console.log(pyodide.globals.get("balance")); // 80, not 70
```

Both calls read the balance before either one writes it:

```mermaid
sequenceDiagram
    participant A as withdraw(10)
    participant S as balance
    participant B as withdraw(20)
    A->>S: reads 100
    Note over A: time.sleep() suspends
    B->>S: reads 100
    Note over B: time.sleep() suspends
    A->>S: resumes and writes 90
    B->>S: resumes and writes 80
    Note over A,B: withdraw(10) is lost
```

The same happens with tasks started from Python:

```python
import asyncio
import time

balance = 100

async def withdraw(amount):
    global balance
    current = balance
    time.sleep(0.01)  # No await, but other tasks run here
    balance = current - amount

await asyncio.gather(withdraw(10), withdraw(20))
print(balance)  # 80, not 70
```

In native Python, {py:func}`time.sleep` blocks the thread, so each `withdraw()`
task runs to the end before the next one starts, and the balance is `70`.

## Making it thread safe

To make it thread safe, we need to make it async-safe. The asynchronous version
should be written as follows:
```python
lock = asyncio.Lock()
balance = 100

async def withdraw_async(amount):
    global balance
    async with lock:
        current = balance
        await asyncio.sleep(0.01)
        balance = current - amount
```

For the synchronous version, we can't use a normal synchronous
{py:class}`threading.Lock` because all virtual threads run on the same real
thread, so waiting for a {py:class}`threading.Lock` blocks thread forever.
Instead we need a lock that stack switches:

The synchronous version requires a stack switching lock:
```python
class Lock:
    def __init__(self):
        self._lock = asyncio.Lock()

    def __enter__(self):
        run_sync(self._lock.acquire())

    def __exit__(self, *args):
        self._lock.release()
```

Then we put this lock around the critical section:
```python
lock = Lock()
balance = 100

def withdraw_sync(amount):
    global balance
    with lock:
        current = balance
        time.sleep(0.01)
        balance = current - amount
```
