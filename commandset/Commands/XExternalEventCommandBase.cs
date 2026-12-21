using Autodesk.Revit.UI;
using CEM_RevitMCP_CommandSet.Utils;
using RevitMCPSDK.API.Base;
using RevitMCPSDK.API.Interfaces;

namespace CEM_RevitMCP_CommandSet.Commands
{
    /// <summary>
    /// The SDK's <see cref="ExternalEventCommandBase"/>, whose wait gives up what Revit has not started
    /// (CEMENGAL/CEM_Workspace#76): every command of this set derives from it.
    /// </summary>
    /// <remarks>
    /// The SDK's base raised its handler's own external event and waited for the handler, and a raise cannot be taken
    /// back: a write still waiting when the person pressed the button and closed ran as soon as Revit was free, and one
    /// whose call had timed out ran later (R77). This base raises its own event instead, which runs the handler through an
    /// <see cref="ExternalEventTurn"/>, and its <see cref="RaiseAndWaitForCompletion"/> hides the SDK's: a run Revit has
    /// not started when the command's time runs out, or when the connection that brought its call closes, never runs;
    /// what Revit already runs finishes. The SDK's own event, made by its constructor, is never raised.
    /// </remarks>
    public abstract class XExternalEventCommandBase : ExternalEventCommandBase
    {
        private readonly ExternalEventTurn _turn = new ExternalEventTurn();
        private readonly ExternalEvent _event;

        protected XExternalEventCommandBase(IWaitableExternalEventHandler handler, UIApplication uiApp)
            : base(handler, uiApp)
        {
            _event = ExternalEvent.Create(new TurnHandler(_turn, handler));
        }

        /// <summary>
        /// Raises the command's event and waits for its run, as the SDK's did: true when Revit ran it, false when the time
        /// ran out (before Revit started it, and then it never runs, or while it runs, and then it finishes).
        /// </summary>
        /// <exception cref="OperationCanceledException">Not run: the call's connection closed, or a newer call of the same
        /// command took its place, before Revit started it.</exception>
        protected new bool RaiseAndWaitForCompletion(int timeoutMilliseconds = 10000) => _turn.RaiseAndWait(() => _event.Raise(), timeoutMilliseconds);

        /// <summary>The handler Revit runs for the event: the command's own, through the turn.</summary>
        private sealed class TurnHandler : IExternalEventHandler
        {
            private readonly ExternalEventTurn _turn;
            private readonly IExternalEventHandler _handler;

            public TurnHandler(ExternalEventTurn turn, IExternalEventHandler handler)
            {
                _turn = turn;
                _handler = handler;
            }

            public void Execute(UIApplication app) => _turn.Execute(() => _handler.Execute(app));

            public string GetName() => _handler.GetName();
        }
    }
}
