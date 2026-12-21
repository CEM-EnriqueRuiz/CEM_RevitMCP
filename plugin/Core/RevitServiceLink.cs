using System;
using System.Threading;
using System.Threading.Tasks;
using Autodesk.Revit.UI;
using CEM_CSharpExtended.Connection.Service;
using CEM_RevitMCP.Utils;

namespace CEM_RevitMCP.Core
{
    /// <summary>
    /// This Revit's link to the RevitMCP service (CEMENGAL/CEM_Workspace#21): CEM_CSharpExtended's
    /// <see cref="CemServiceLink"/> with what is Revit's own (CEMENGAL/CEM_Workspace#68). The link itself (the outbound
    /// WebSocket to <c>/revit/connect</c>, its reconnects, the close codes 4401, 4409 and 4503, the listener's owner on
    /// this computer, the session's files) is the library's, shared with every other application. Here are only:
    /// <list type="bullet">
    /// <item>the values of this application (<see cref="App"/>): its folder, its route, its port and its two names;</item>
    /// <item>one session for this Revit process (CEMENGAL/CEM_Workspace#59);</item>
    /// <item>the execution: each request runs through the same dispatch as the local socket
    /// (<see cref="JsonRpcEndpoint.Dispatch"/>), so it reaches the audit log;</item>
    /// <item>Revit's events: the active document's title is the session's label, and Revit's closing ends the link, attached or not;</item>
    /// <item>the words a person reads when the link ended.</item>
    /// </list>
    /// </summary>
    public sealed class RevitServiceLink : JsonRpcEndpoint
    {
        /// <summary>
        /// What Revit gives the library. The folder, the route and the port are the same in the service's profile
        /// (server/cem_revit_mcp/profile.py); an add-in built before #68 used these same values.
        /// </summary>
        public static readonly CemServiceApp App = new CemServiceApp(McpLocalFiles.App, "/revit", 7445, "RevitMCP", "Revit");

        /// <summary>
        /// How many requests the link hands to Revit at once. Revit runs one command at a time and queues the rest itself
        /// (<see cref="ExternalEventManager"/>): after the service gives a call up (120 s), its next request must wait in
        /// that queue as it always did, not be refused by the link, which refuses one more than this number.
        /// </summary>
        public const int ConcurrentCalls = 64;

        private static RevitServiceLink _instance;
        private readonly CemServiceLink _link;
        private UIApplication _labelSource;

        public static RevitServiceLink Instance => _instance ?? (_instance = new RevitServiceLink());

        private RevitServiceLink()
        {
            _logger = new Logger();
            Files = new CemServiceFiles(App);
            // One session for the whole process: this object is made once.
            _link = new CemServiceLink(App, new CemServiceSession(), Files, new CemServiceLinkOptions(RunAsync)
            {
                ConcurrentCalls = ConcurrentCalls,
                Log = line => _logger.Info("{0}", line),
            });
        }

        /// <summary>The person's files for this application: the saved session and the remembered «Servicio».</summary>
        public CemServiceFiles Files { get; }

        public bool IsRunning => _link.IsRunning;

        /// <summary>Why the last <see cref="Start"/> did not connect; null when it did.</summary>
        public string Detail => _link.Detail;

        /// <summary>How the connected dialog names this Revit (#59), as the person's MCP client lists it.</summary>
        public string ThisRevit => _link.Description;

        /// <summary>
        /// Why this Revit is not attached, for the person to read: its last start did not connect, which is newer, or else the
        /// link ended by itself; null when neither (CEMENGAL/CEM_Workspace#76).
        /// </summary>
        public string NotConnectedBecause =>
            _link.Detail != null ? $"El último intento no conectó ({_link.Detail})." : Words(_link.EndedBecause);

        /// <summary>The words of each end the person did not ask for, in Spanish, as every text a person reads.</summary>
        public static string Words(CemServiceLinkEnd? because)
        {
            switch (because)
            {
                case CemServiceLinkEnd.SessionExpired: return "La sesión de CEM ha caducado.";
                case CemServiceLinkEnd.Replaced: return "Una conexión más nueva de este mismo Revit ocupó su lugar.";
                default: return null;
            }
        }

        /// <summary>
        /// Attaches this Revit to <paramref name="signIn"/>'s service and keeps the link in the background. Called on Revit's
        /// thread, which waits for it: the library captures nothing from the caller's thread.
        /// </summary>
        public CemServiceLinkOutcome Start(UIApplication uiApp, CommandExecutor executor, CemServiceSignIn signIn)
        {
            _commandExecutor = executor ?? throw new ArgumentNullException(nameof(executor));
            // Before the start, not once attached: when the service does not answer, the session the person signed in with is
            // already saved, and closing Revit deletes it too (CEMENGAL/CEM_Workspace#76).
            HookShutdown(uiApp);
            _link.SetDocumentAsync(ActiveDocument(uiApp)).GetAwaiter().GetResult();
            CemServiceLinkOutcome outcome = _link.StartAsync(signIn).GetAwaiter().GetResult();
            if (outcome != CemServiceLinkOutcome.Connected) return outcome;
            HookLabel(uiApp);
            return outcome;
        }

        public override void Stop() => _link.StopAsync().GetAwaiter().GetResult();

        // One request of the service: the envelope the library read and wrote again, never the text it received.
        private Task<string> RunAsync(string request, CancellationToken stop) => Task.FromResult(Dispatch(request, stop));

        // #59: the active document's title, read on Revit's thread (Start, the events); null when none is open.
        private static string ActiveDocument(UIApplication uiApp)
        {
            try
            {
                return uiApp?.ActiveUIDocument?.Document?.Title;
            }
            catch
            {
                return null;
            }
        }

        // Once per Revit session, as HookShutdown: the link may end on a thread where Revit refuses to remove a handler, so
        // both stay. With the link off they send nothing.
        private void HookLabel(UIApplication uiApp)
        {
            if (_labelSource != null) return;
            uiApp.ViewActivated += OnViewActivated;
            uiApp.Application.DocumentClosed += OnDocumentClosed;
            _labelSource = uiApp;
        }

        // The library tells the service only a title that changed, and only while the link is on.
        private void OnViewActivated(object sender, Autodesk.Revit.UI.Events.ViewActivatedEventArgs e) =>
            _ = _link.SetDocumentAsync(e.Document?.Title);

        private void OnDocumentClosed(object sender, Autodesk.Revit.DB.Events.DocumentClosedEventArgs e) =>
            _ = _link.SetDocumentAsync(ActiveDocument(_labelSource));
    }
}
