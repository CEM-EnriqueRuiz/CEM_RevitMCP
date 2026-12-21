# How a tool's write waits for Revit (CEMENGAL/CEM_Workspace#76), for tests/plugin/test_external_event_turn.py: the
# command set's ExternalEventTurn, from its built DLL, given the call's closing by the add-in's CommandExecutor.WithClosing,
# from its built DLL. QaWrite is a write as XExternalEventCommandBase makes one: its handler's parameter is set, then the
# turn raises and waits for the command's time. Nothing here is Revit: a raise only counts, and "Revit is free" is a call
# of Idle, which runs the turn as Revit runs the external event. Neither DLL writes a file here (no Logger, no ActionLogger):
# their log folder is the person's own temp. Prints one JSON object.
param(
  [Parameter(Mandatory = $true)][string]$Plugin,
  [Parameter(Mandatory = $true)][string]$CommandSet
)
$ErrorActionPreference = 'Stop'

# The compiled code below names both DLLs, which load from their own folders (as Revit loads them): the resolver gives the
# loaded ones back to it, from any thread.
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Reflection;
public static class QaResolver
{
    private static readonly Dictionary<string, Assembly> Loaded = new Dictionary<string, Assembly>(StringComparer.OrdinalIgnoreCase);
    public static void Install(string[] paths)
    {
        foreach (string path in paths) { Assembly a = Assembly.LoadFrom(path); Loaded[a.GetName().Name] = a; }
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender, ResolveEventArgs e)
        {
            Assembly a;
            return Loaded.TryGetValue(new AssemblyName(e.Name).Name, out a) ? a : null;
        };
    }
}
"@
[QaResolver]::Install(@($Plugin, $CommandSet))

$sdk = Join-Path (Split-Path $Plugin) 'RevitMCPSDK.dll'
$json = Join-Path (Split-Path $Plugin) 'Newtonsoft.Json.dll'
Add-Type -ReferencedAssemblies @($Plugin, $CommandSet, $sdk, $json, 'System.dll', 'System.Core.dll') -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using CEM_RevitMCP.Core;
using CEM_RevitMCP_CommandSet.Utils;

public class QaWrite
{
    private readonly ExternalEventTurn _turn = new ExternalEventTurn();
    private readonly List<string> _ran = new List<string>();
    private int _raises;
    private string _text;
    public readonly ManualResetEvent Running = new ManualResetEvent(false);
    public readonly ManualResetEvent Release = new ManualResetEvent(true);

    public int Raises { get { return Thread.VolatileRead(ref _raises); } }

    public string Execute(string text, int ms)
    {
        _text = text;
        if (!_turn.RaiseAndWait(delegate { Interlocked.Increment(ref _raises); }, ms))
            throw new TimeoutException("qa: timed out");
        return "wrote " + _text;
    }

    public void Idle()
    {
        _turn.Execute(delegate { Running.Set(); Release.WaitOne(); lock (_ran) _ran.Add("wrote " + _text); });
    }

    public string[] Ran() { lock (_ran) return _ran.ToArray(); }
}

public sealed class QaCall
{
    public readonly Task<string> Answer;

    public QaCall(QaWrite qa, string text, int ms, CancellationToken closing)
    {
        Answer = Task.Factory.StartNew(delegate
        {
            try { return "ok: " + CommandExecutor.WithClosing<string>(closing, delegate { return qa.Execute(text, ms); }); }
            catch (OperationCanceledException e) { return "not run: " + e.Message; }
            catch (Exception e) { return "error: " + e.GetType().Name + ": " + e.Message; }
        }, CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);
    }

    public string Within(int ms) { return Answer.Wait(ms) ? Answer.Result : null; }
}

public static class QaTurns
{
    private static bool Until(Func<bool> done, int ms)
    {
        Stopwatch clock = Stopwatch.StartNew();
        while (!done()) { if (clock.ElapsedMilliseconds > ms) return false; Thread.Sleep(5); }
        return true;
    }

    private static Dictionary<string, object> Case(QaWrite qa, params object[] pairs)
    {
        var found = new Dictionary<string, object>();
        for (int i = 0; i < pairs.Length; i += 2) found[(string)pairs[i]] = pairs[i + 1];
        found["raises"] = qa.Raises;
        found["ran"] = qa.Ran();
        return found;
    }

    public static Dictionary<string, object> Run()
    {
        var result = new Dictionary<string, object>();

        // The control: Revit free while it waits, the write runs once and its call has its answer.
        {
            var qa = new QaWrite();
            var call = new QaCall(qa, "control", 10000, CancellationToken.None);
            Until(delegate { return qa.Raises == 1; }, 5000);
            qa.Idle();
            result["control"] = Case(qa, "answer", call.Within(5000));
        }

        // R77: the person presses the button (the link closes) while the write waits for Revit. Its call ends at once,
        // and when Revit is free the write does not run.
        {
            var qa = new QaWrite();
            var closing = new CancellationTokenSource();
            var call = new QaCall(qa, "esperando", 20000, closing.Token);
            Until(delegate { return qa.Raises == 1; }, 5000);
            Stopwatch clock = Stopwatch.StartNew();
            closing.Cancel();
            string answer = call.Within(5000);
            long took = clock.ElapsedMilliseconds;
            qa.Idle();
            result["closedWhileWaiting"] = Case(qa, "answer", answer, "tookMs", took);
        }

        // R77: the agent was told it timed out; Revit, free later, does not run it.
        {
            var qa = new QaWrite();
            var call = new QaCall(qa, "tarde", 300, CancellationToken.None);
            string answer = call.Within(5000);
            qa.Idle();
            result["timedOutWaiting"] = Case(qa, "answer", answer);
        }

        // Closed before it was sent: nothing is raised.
        {
            var qa = new QaWrite();
            var closing = new CancellationTokenSource();
            closing.Cancel();
            var call = new QaCall(qa, "cerrada", 20000, closing.Token);
            string answer = call.Within(5000);
            qa.Idle();
            result["closedBefore"] = Case(qa, "answer", answer);
        }

        // What Revit already runs when the link closes finishes, and its call waits for it.
        {
            var qa = new QaWrite();
            qa.Release.Reset();
            var closing = new CancellationTokenSource();
            var call = new QaCall(qa, "corriendo", 20000, closing.Token);
            Until(delegate { return qa.Raises == 1; }, 5000);
            var revit = new Thread(qa.Idle);
            revit.Start();
            qa.Running.WaitOne(5000);
            closing.Cancel();
            string early = call.Within(500);
            qa.Release.Set();
            string answer = call.Within(5000);
            revit.Join(5000);
            result["closedWhileRunning"] = Case(qa, "early", early, "answer", answer);
        }

        // What Revit already runs when the time runs out finishes too: its call is told it timed out (send_code's
        // STILL RUNNING and its late line, decision 0027).
        {
            var qa = new QaWrite();
            qa.Release.Reset();
            var call = new QaCall(qa, "larga", 500, CancellationToken.None);
            Until(delegate { return qa.Raises == 1; }, 5000);
            var revit = new Thread(qa.Idle);
            revit.Start();
            qa.Running.WaitOne(5000);
            string answer = call.Within(5000);
            string[] before = qa.Ran();
            qa.Release.Set();
            revit.Join(5000);
            result["timedOutRunning"] = Case(qa, "answer", answer, "ranBefore", before);
        }

        // A newer call of the same tool after one that timed out: Revit runs only the newer one, once, though the
        // older raise may still be pending (Revit runs a raised event once).
        {
            var qa = new QaWrite();
            var old = new QaCall(qa, "vieja", 300, CancellationToken.None);
            string oldAnswer = old.Within(5000);
            var call = new QaCall(qa, "nueva", 10000, CancellationToken.None);
            Until(delegate { return qa.Raises == 2; }, 5000);
            qa.Idle();
            qa.Idle();
            result["newerAfterTimeout"] = Case(qa, "old", oldAnswer, "answer", call.Within(5000));
        }

        // Two calls of the same tool at once share its handler's parameters: the older one, not started, gives way
        // and says so; only the newer one runs.
        {
            var qa = new QaWrite();
            var first = new QaCall(qa, "primera", 10000, CancellationToken.None);
            Until(delegate { return qa.Raises == 1; }, 5000);
            var second = new QaCall(qa, "segunda", 10000, CancellationToken.None);
            Until(delegate { return qa.Raises == 2; }, 5000);
            string firstAnswer = first.Within(5000);
            qa.Idle();
            result["newerAtOnce"] = Case(qa, "first", firstAnswer, "answer", second.Within(5000));
        }

        // WithClosing puts the call's closing in the thread's slot only while the command runs, nested calls included.
        {
            var slot = new Dictionary<string, object>();
            var thread = new Thread(delegate()
            {
                var outer = new CancellationTokenSource();
                var inner = new CancellationTokenSource();
                slot["before"] = ExternalEventTurn.CallClosing.CanBeCanceled;
                CommandExecutor.WithClosing<object>(outer.Token, delegate
                {
                    slot["outer"] = ExternalEventTurn.CallClosing == outer.Token;
                    CommandExecutor.WithClosing<object>(inner.Token, delegate { slot["inner"] = ExternalEventTurn.CallClosing == inner.Token; return null; });
                    slot["outerAgain"] = ExternalEventTurn.CallClosing == outer.Token;
                    return null;
                });
                slot["after"] = ExternalEventTurn.CallClosing.CanBeCanceled;
                try { CommandExecutor.WithClosing<object>(outer.Token, delegate { throw new InvalidOperationException("qa"); }); }
                catch (InvalidOperationException) { }
                slot["afterThrow"] = ExternalEventTurn.CallClosing.CanBeCanceled;
            });
            thread.Start();
            thread.Join(5000);
            slot["names"] = new[] { CommandExecutor.CallClosingSlot, ExternalEventTurn.ClosingSlot };
            result["slot"] = slot;
        }
        return result;
    }
}
"@

$result = [QaTurns]::Run()
$result | ConvertTo-Json -Depth 6 -Compress
