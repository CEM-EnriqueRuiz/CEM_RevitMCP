using System.Threading;

namespace CEM_RevitMCP_CommandSet.Utils
{
    /// <summary>
    /// The turn a command's call takes on Revit's main thread (CEMENGAL/CEM_Workspace#76): what Revit has not started when
    /// its call is given up never runs; what it already runs finishes.
    /// </summary>
    /// <remarks>
    /// <para>
    /// Revit runs an external event once it is free, and nothing takes a raise back. So each call is a run: the command
    /// raises its event and waits for its run, and Revit, running the event, runs the run it finds, if it was not given up.
    /// A run is given up when the command's time runs out before Revit starts it, when the connection that brought its call
    /// closes first (the person pressed the button and closed), or when a newer call of the same command takes its place
    /// (the handler's parameters are shared, so it could only run with the newer call's). A run Revit has started is
    /// waited for: the call keeps its time, and on closing it waits the rest of it. This is Civil 3D's WriteQueue for an
    /// external event.
    /// </para>
    /// <para>
    /// The closing comes from the add-in, which loads this command set by reflection and so cannot be referenced: its
    /// CommandExecutor puts the call's <see cref="CancellationToken"/> in the thread's data slot named
    /// <see cref="ClosingSlot"/> while the command runs on that thread. No native counterpart: Revit's ExternalEvent has no
    /// way to withdraw a raise.
    /// </para>
    /// </remarks>
    public sealed class ExternalEventTurn
    {
        /// <summary>The thread's data slot the add-in's CommandExecutor puts the call's closing in (its CallClosingSlot).</summary>
        public const string ClosingSlot = "CEM_RevitMCP.CallClosing";

        private const string Closed = "Not run: the connection that brought this call closed before Revit started it.";
        private const string Newer = "Not run: a newer call of the same tool took its place before Revit started it.";

        private Run _raised;

        /// <summary>The closing of the call this thread runs, or <see cref="CancellationToken.None"/> outside one.</summary>
        public static CancellationToken CallClosing =>
            Thread.GetData(Thread.GetNamedDataSlot(ClosingSlot)) is CancellationToken closing ? closing : CancellationToken.None;

        /// <summary>
        /// Raises the command's event for a new run and waits for it, at most <paramref name="timeoutMilliseconds"/>.
        /// True when Revit ran it. False when the time ran out: before Revit started it (it never runs), or while Revit
        /// runs it (it finishes).
        /// </summary>
        /// <exception cref="System.OperationCanceledException">It was not run: its call's connection closed, or a newer
        /// call of the same command took its place, before Revit started it.</exception>
        public bool RaiseAndWait(System.Action raise, int timeoutMilliseconds)
        {
            CancellationToken closing = CallClosing;
            if (closing.IsCancellationRequested)
                throw new System.OperationCanceledException(Closed, closing);

            var run = new Run();
            Interlocked.Exchange(ref _raised, run)?.GiveUp(Run.Replaced);
            raise();
            switch (run.Wait(timeoutMilliseconds, closing))
            {
                case Run.Ran:
                    return true;
                case Run.Closed:
                    throw new System.OperationCanceledException(Closed, closing);
                case Run.Replaced:
                    throw new System.OperationCanceledException(Newer, closing);
                default:
                    return false;
            }
        }

        /// <summary>What Revit does when it runs the event: the latest run, if it was not given up. Once per raise.</summary>
        public void Execute(System.Action work) => Interlocked.Exchange(ref _raised, null)?.Start(work);

        private sealed class Run
        {
            public const int Raised = 0, Running = 1, Ran = 2, TimedOut = 3, Closed = 4, Replaced = 5;

            private readonly ManualResetEvent _ended = new ManualResetEvent(false);
            private int _state;

            public void Start(System.Action work)
            {
                if (Interlocked.CompareExchange(ref _state, Running, Raised) != Raised)
                    return;
                try
                {
                    work();
                }
                finally
                {
                    Volatile.Write(ref _state, Ran);
                    _ended.Set();
                }
            }

            /// <summary>Gives the run up, for <paramref name="why"/>, if Revit has not started it.</summary>
            public bool GiveUp(int why)
            {
                if (Interlocked.CompareExchange(ref _state, why, Raised) != Raised)
                    return false;
                _ended.Set();
                return true;
            }

            /// <summary>Its state when its wait ends: ran, given up (and why), or still running.</summary>
            public int Wait(int timeoutMilliseconds, CancellationToken closing)
            {
                var clock = System.Diagnostics.Stopwatch.StartNew();
                WaitHandle[] ends = closing.CanBeCanceled
                    ? new[] { _ended, closing.WaitHandle }
                    : new WaitHandle[] { _ended };
                int ended = WaitHandle.WaitAny(ends, timeoutMilliseconds);
                bool closed = ended == 1;
                // Revit started it when it cannot be given up: what runs finishes, and on closing its call waits the
                // rest of its time.
                if (ended != 0 && !GiveUp(closed ? Closed : TimedOut) && closed)
                    _ended.WaitOne(System.Math.Max(0, timeoutMilliseconds - (int)clock.ElapsedMilliseconds));
                return Volatile.Read(ref _state);
            }
        }
    }
}
