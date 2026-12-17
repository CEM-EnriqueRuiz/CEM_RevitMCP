using System;
using System.IO;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Autodesk.Revit.UI;
using CEM_RevitMCP.Configuration;
using CEM_RevitMCP.Security;
using CEM_RevitMCP.Utils;
using RevitMCPSDK.API.Models.JsonRPC;

namespace CEM_RevitMCP.Core
{
    /// <summary>
    /// This Revit's link to the RevitMCP service on NES (CEMENGAL/CEM_Workspace#21): an outbound WebSocket to
    /// <c>/revit/connect</c>, opened with the user's CEM session token after RevitAuth's licence check and the login
    /// dialog. The service sends the JSON-RPC requests of the user's own MCP calls (the same user id only, the tools their
    /// CEM role reaches); each runs through the same dispatch as the local socket (<see cref="JsonRpcEndpoint"/>) and
    /// its answer goes back. The link survives a network drop and the sign-in service being unavailable (4503, CEM_API down
    /// or failing: QA-3), reconnecting with the same session and keeping its file; it ends when the service closes it with
    /// 4401 (the session expired: the ribbon command asks for the login again) or 4409 (a newer link of this same Revit's
    /// session took over), on Stop, and when Revit closes. The session file goes with it. On a plain ws:// link (a Debug build, this
    /// machine) the session is sent only to a listener this Windows user owns (<see cref="LoopbackListenerOwner"/>, SEC-3).
    /// Several Revits per person (CEMENGAL/CEM_Workspace#59): the link names this Revit's session
    /// (<see cref="ServiceSession"/>, <c>?session=</c>), so 4409 means a newer link of this same Revit session, never
    /// another Revit; it tells the service this Revit's label (machine, process id, active document) when it attaches and
    /// whenever the active document changes; and while attached it keeps this Revit's own copy of the session
    /// (<see cref="McpSessionToken.SaveOwn"/>), so the person's MCP client still reaches the others when this one closes.
    /// </summary>
    public sealed class ServiceLink : JsonRpcEndpoint
    {
        public const int CloseSignIn = 4401;
        public const int CloseReplaced = 4409;
        public const int CloseTryAgain = 4503;  // the service cannot check the session now: keep it, retry

        private static readonly TimeSpan ConnectTimeout = TimeSpan.FromSeconds(15);
        // The service closes a refused session right after the handshake; a link still open after this is attached.
        private static readonly TimeSpan RefusalWait = TimeSpan.FromSeconds(2);
        // Keeps an idle link from being closed on the way: a proxy, the VPN or a NAT may drop a WebSocket that stays silent
        // (Cloudflare's tunnel did after about 100 s, until CEMENGAL/CEM_Workspace#41 moved the service behind the VPN).
        private static readonly TimeSpan KeepAlive = TimeSpan.FromSeconds(20);
        private static readonly int[] ReconnectSeconds = { 2, 5, 10, 20, 30 };

        private static ServiceLink _instance;
        private readonly object _gate = new object();
        private readonly SemaphoreSlim _sending = new SemaphoreSlim(1, 1);
        private CancellationTokenSource _stop;
        private ClientWebSocket _socket;
        private Uri _uri;
        private string _token;
        private UIApplication _labelSource;
        private string _document;  // the active document's title as last told to the service, null when none

        public static ServiceLink Instance => _instance ?? (_instance = new ServiceLink());

        private ServiceLink()
        {
            _logger = new Logger();
        }

        public enum Outcome
        {
            Connected,
            SignInNeeded,
            Unreachable,
        }

        public bool IsRunning
        {
            get { lock (_gate) return _stop != null; }
        }

        /// <summary>Why the link last ended, for the ribbon command to say; null while it runs or before it ever did.</summary>
        public string EndedBecause { get; private set; }

        /// <summary>
        /// Attaches this Revit to the service with <paramref name="token"/> and keeps the link in the background.
        /// <see cref="Outcome.SignInNeeded"/> when the service refuses the session (expired or unknown: log in again);
        /// <see cref="Outcome.Unreachable"/> when the service cannot be reached (<paramref name="detail"/> says why).
        /// </summary>
        public Outcome Start(UIApplication uiApp, CommandExecutor executor, string serviceUrl, string token, out string detail)
        {
            // A link already running ends first; its session file stays when it is the one this start uses.
            UnhookShutdown();
            End("replaced by a new sign-in", token);
            UnhookLabel();
            _commandExecutor = executor ?? throw new ArgumentNullException(nameof(executor));
            var stop = new CancellationTokenSource();
            lock (_gate)
            {
                _uri = ServiceAddress.ConnectUri(serviceUrl, ServiceSession.Id);
                _token = token;
            }

            Link link;
            try
            {
                link = Task.Run(() => OpenAsync(stop.Token)).GetAwaiter().GetResult();
            }
            catch (Exception ex)
            {
                detail = Innermost(ex).Message;
                _logger.Warning("The RevitMCP service at {0} is not reachable: {1}", _uri, detail);
                return Outcome.Unreachable;
            }
            if (link.Refused)
            {
                detail = link.Reason;
                if (link.CloseCode != CloseSignIn) return Outcome.Unreachable;
                McpSessionToken.Delete(token);
                return Outcome.SignInNeeded;
            }

            lock (_gate)
            {
                _stop = stop;
                _socket = link.Socket;
                EndedBecause = null;
            }
            HookShutdown(uiApp);
            try
            {
                McpSessionToken.SaveOwn(ServiceSession.Id, token);
            }
            catch (Exception ex)
            {
                _logger.Warning("This Revit's own copy of the session could not be saved: {0}", ex.Message);
            }
            HookLabel(uiApp);
            Task.Run(() => RunAsync(link, stop.Token));
            _ = Task.Run(() => SendLabelAsync(link.Socket, stop.Token));
            _logger.Info("Attached to the RevitMCP service at {0}", _uri);
            _logger.Info("This Revit's session on the service: {0}", ServiceSession.Id);
            detail = null;
            return Outcome.Connected;
        }

        public override void Stop()
        {
            UnhookShutdown();
            End("stopped");
            UnhookLabel();
        }

        /// <summary>How the connected dialog names this Revit (#59), as the person's MCP client lists it.</summary>
        public string ThisRevit
        {
            get { lock (_gate) return ServiceSession.Describe(ServiceSession.Machine, ServiceSession.ProcessId, _document, ServiceSession.Id); }
        }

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

        private void HookLabel(UIApplication uiApp)
        {
            lock (_gate) _document = ActiveDocument(uiApp);
            if (_labelSource != null) return;
            uiApp.ViewActivated += OnViewActivated;
            uiApp.Application.DocumentClosed += OnDocumentClosed;
            _labelSource = uiApp;
        }

        private void UnhookLabel()
        {
            var source = _labelSource;
            if (source == null) return;
            _labelSource = null;
            try
            {
                source.ViewActivated -= OnViewActivated;
                source.Application.DocumentClosed -= OnDocumentClosed;
            }
            catch (Exception ex)
            {
                // Outside an API context Revit refuses the change; the handlers send nothing once the link is off.
                _logger.Warning("The Revit document handlers could not be removed: {0}", ex.Message);
            }
        }

        private void OnViewActivated(object sender, Autodesk.Revit.UI.Events.ViewActivatedEventArgs e) =>
            DocumentChanged(e.Document?.Title);

        private void OnDocumentClosed(object sender, Autodesk.Revit.DB.Events.DocumentClosedEventArgs e) =>
            DocumentChanged(ActiveDocument(_labelSource));

        // Tells the service the new active document, only when it changed and the link is on.
        private void DocumentChanged(string document)
        {
            ClientWebSocket socket;
            CancellationToken stop;
            lock (_gate)
            {
                if (_stop == null || _socket == null || string.Equals(_document, document, StringComparison.Ordinal)) return;
                _document = document;
                socket = _socket;
                stop = _stop.Token;
            }
            _ = Task.Run(() => SendLabelAsync(socket, stop));
        }

        // The session/label notification (no id: the service answers nothing), on the link's one sender.
        private async Task SendLabelAsync(ClientWebSocket socket, CancellationToken stop)
        {
            string document;
            lock (_gate) document = _document;
            byte[] bytes = Encoding.UTF8.GetBytes(ServiceSession.LabelNotification(ServiceSession.Machine, ServiceSession.ProcessId, document));
            try
            {
                await _sending.WaitAsync(stop).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                return;
            }
            try
            {
                if (socket.State == WebSocketState.Open)
                    await socket.SendAsync(new ArraySegment<byte>(bytes), WebSocketMessageType.Text, true, stop).ConfigureAwait(false);
            }
            catch (Exception ex) when (!(ex is OperationCanceledException))
            {
                _logger.Warning("This Revit's label could not be sent to the RevitMCP service: {0}", Innermost(ex).Message);
            }
            catch (OperationCanceledException)
            {
                // the link ended
            }
            finally
            {
                _sending.Release();
            }
        }

        // The service identified the caller and routed the call to this user's own Revit, on a link this user opened with
        // their own session: there is no per-request secret here, unlike the local socket's (decision 0022).
        protected override string Authorize(JsonRPCRequest request) => null;

        // Ends the link and deletes its session file, unless that session is <paramref name="keep"/> (a restart with it).
        private void End(string because, string keep = null)
        {
            CancellationTokenSource stop;
            ClientWebSocket socket;
            string token;
            lock (_gate)
            {
                stop = _stop;
                socket = _socket;
                token = _token;
                _stop = null;
                _socket = null;
            }
            if (stop == null) return;
            EndedBecause = because;
            stop.Cancel();
            try
            {
                if (socket != null && socket.State == WebSocketState.Open)
                    socket.CloseOutputAsync(WebSocketCloseStatus.NormalClosure, because, CancellationToken.None).Wait(2000);
            }
            catch
            {
                // already gone
            }
            socket?.Dispose();
            McpSessionToken.DeleteOwn(ServiceSession.Id);
            if (token != keep) McpSessionToken.Delete(token);
            _logger.Info("Detached from the RevitMCP service: {0}", because);
        }

        private async Task<Link> OpenAsync(CancellationToken stop)
        {
            Uri uri;
            string token;
            lock (_gate)
            {
                uri = _uri;
                token = _token;
            }
            // SEC-3: in the clear, on this machine, the session goes only to a listener of this Windows user.
            if (uri.Scheme == "ws") LoopbackListenerOwner.RequireCurrentUser(uri.Port);
            var socket = new ClientWebSocket();
            socket.Options.SetRequestHeader("Authorization", "Bearer " + token);
            socket.Options.KeepAliveInterval = KeepAlive;
            using (var timeout = CancellationTokenSource.CreateLinkedTokenSource(stop))
            {
                timeout.CancelAfter(ConnectTimeout);
                await socket.ConnectAsync(uri, timeout.Token).ConfigureAwait(false);
            }

            var first = ReceiveAsync(socket, stop);
            var done = await Task.WhenAny(first, Task.Delay(RefusalWait, stop)).ConfigureAwait(false);
            if (done == first && first.Result.Closed)
            {
                socket.Dispose();
                var received = first.Result;
                return Link.Refusal(received.CloseCode == CloseSignIn
                    ? "the CEM session is not valid any more"
                    : received.CloseCode == CloseTryAgain
                        ? "the sign-in service is unavailable; try again shortly"
                        : $"the service closed the link ({received.CloseCode}: {received.CloseReason})", received.CloseCode);
            }
            return new Link(socket, first);
        }

        private async Task RunAsync(Link link, CancellationToken stop)
        {
            var socket = link.Socket;
            var pending = link.First;
            while (!stop.IsCancellationRequested)
            {
                Received received;
                try
                {
                    received = await pending.ConfigureAwait(false);
                }
                catch (Exception) when (!stop.IsCancellationRequested)
                {
                    received = Received.Dropped;
                }
                catch (Exception)
                {
                    return;
                }

                if (!received.Closed)
                {
                    var request = received.Text;
                    _ = Task.Run(() => AnswerAsync(socket, request, stop));
                    pending = ReceiveAsync(socket, stop);
                    continue;
                }
                if (stop.IsCancellationRequested) return;
                if (received.CloseCode == CloseSignIn)
                {
                    End("the CEM session expired: press CEM_RevitMCP and sign in again");
                    return;
                }
                if (received.CloseCode == CloseReplaced)
                {
                    End("this Revit's session was attached again by a newer link to the service");
                    return;
                }

                // A network drop: the same session, again, until it works, the service refuses it, or Stop. The sign-in
                // service being unavailable (4503, or any close but 4401/4409) is no refusal: the session is kept (QA-3).
                socket.Dispose();
                _logger.Warning("The link to the RevitMCP service dropped; reconnecting");
                Link again = null;
                for (int attempt = 0; again == null && !stop.IsCancellationRequested; attempt++)
                {
                    try
                    {
                        await Task.Delay(TimeSpan.FromSeconds(ReconnectSeconds[Math.Min(attempt, ReconnectSeconds.Length - 1)]), stop)
                            .ConfigureAwait(false);
                        Link tried = await OpenAsync(stop).ConfigureAwait(false);
                        if (tried.Refused && !EndsTheSession(tried.CloseCode))
                        {
                            _logger.Warning("The RevitMCP service cannot check the session now ({0}); keeping it and retrying", tried.Reason);
                            continue;
                        }
                        again = tried;
                    }
                    catch (OperationCanceledException) when (stop.IsCancellationRequested)
                    {
                        return;
                    }
                    catch (Exception ex)
                    {
                        _logger.Warning("Reconnecting to the RevitMCP service failed: {0}", Innermost(ex).Message);
                    }
                }
                if (again == null) return;
                if (again.Refused)
                {
                    End(again.CloseCode == CloseReplaced
                        ? "this Revit's session was attached again by a newer link to the service"
                        : "the CEM session expired: press CEM_RevitMCP and sign in again");
                    return;
                }

                lock (_gate) _socket = again.Socket;
                socket = again.Socket;
                pending = again.First;
                _ = Task.Run(() => SendLabelAsync(again.Socket, stop));
                _logger.Info("Reattached to the RevitMCP service at {0}", _uri);
            }
        }

        // One request: the same dispatch as the local socket (it waits for Revit's external event), then its answer.
        private async Task AnswerAsync(ClientWebSocket socket, string request, CancellationToken stop)
        {
            string response = ProcessJsonRPCRequest(request);
            byte[] bytes = Encoding.UTF8.GetBytes(response);
            await _sending.WaitAsync(stop).ConfigureAwait(false);
            try
            {
                if (socket.State == WebSocketState.Open)
                    await socket.SendAsync(new ArraySegment<byte>(bytes), WebSocketMessageType.Text, true, stop).ConfigureAwait(false);
            }
            catch (Exception ex) when (!(ex is OperationCanceledException))
            {
                _logger.Warning("An answer to the RevitMCP service could not be sent: {0}", Innermost(ex).Message);
            }
            finally
            {
                _sending.Release();
            }
        }

        // One whole message: its text, or how the link closed.
        private static async Task<Received> ReceiveAsync(ClientWebSocket socket, CancellationToken stop)
        {
            var buffer = new ArraySegment<byte>(new byte[64 * 1024]);
            using (var message = new MemoryStream())
            {
                while (true)
                {
                    WebSocketReceiveResult result = await socket.ReceiveAsync(buffer, stop).ConfigureAwait(false);
                    if (result.MessageType == WebSocketMessageType.Close)
                        return new Received(null, (int?)result.CloseStatus, result.CloseStatusDescription);
                    message.Write(buffer.Array, buffer.Offset, result.Count);
                    if (result.EndOfMessage)
                        return new Received(Encoding.UTF8.GetString(message.ToArray()), null, null);
                }
            }
        }

        // Only the service's own verdicts end the session: 4401 (refused) and 4409 (replaced). Anything else is retried.
        private static bool EndsTheSession(int? closeCode) => closeCode == CloseSignIn || closeCode == CloseReplaced;

        private static Exception Innermost(Exception ex)
        {
            while (ex.InnerException != null) ex = ex.InnerException;
            return ex;
        }

        private sealed class Received
        {
            public static readonly Received Dropped = new Received(null, null, "dropped");

            public Received(string text, int? closeCode, string closeReason)
            {
                Text = text;
                CloseCode = closeCode;
                CloseReason = closeReason;
            }

            public string Text { get; }
            public int? CloseCode { get; }
            public string CloseReason { get; }
            public bool Closed => Text == null;
        }

        private sealed class Link
        {
            public Link(ClientWebSocket socket, Task<Received> first)
            {
                Socket = socket;
                First = first;
            }

            private Link(string reason, int? closeCode)
            {
                Reason = reason;
                CloseCode = closeCode;
                Refused = true;
            }

            public static Link Refusal(string reason, int? closeCode) => new Link(reason, closeCode);

            public ClientWebSocket Socket { get; }
            public Task<Received> First { get; }
            public bool Refused { get; }
            public string Reason { get; }
            public int? CloseCode { get; }
        }
    }
}
