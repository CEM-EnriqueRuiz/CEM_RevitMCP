using Autodesk.Revit.Attributes;
using Autodesk.Revit.UI;
using CEM_RevitMCP.Configuration;
using CEM_RevitMCP.Security;
using CEM_RevitMCP.UI;
using CEM_RevitAuth;
using System;

namespace CEM_RevitMCP.Core
{
    [Transaction(TransactionMode.Manual)]
    public class MCPServiceConnection : AuthenticatedExternalCommand
    {
        // Inheriting AuthenticatedExternalCommand seals Execute() to run EnsureAuthorized()
        // first; ExecuteAuthorized() (below) only runs with a valid CEM license. This ensures
        // the socket listener — which arms the MCP external-event handlers — and the service link never start for an
        // unlicensed user, beyond the ribbon button's Enabled flag.
        //
        // CEMENGAL/CEM_Workspace#21: after the licence, the person chooses in the login window.
        // - Default: this PC only, read-only (cem-revitmcp-default): the local socket, which runs only the read-only
        //   commands (ReadOnlyCommands), whatever calls it.
        // - Sign in with their CEM account (CEM_API's own login): the local socket as above, and this Revit attached to
        //   the RevitMCP service (cem-revitmcp in production, cem-revitmcp-local on this machine, by the build), where
        //   their Claude Code reaches it with the tools their CEM role allows.
        // - Cancel: nothing changes.
        // A saved session reconnects without asking. Pressed again, the command closes both, or offers to sign in when
        // the service link is not on (the default mode, or an expired session).
        protected override void ExecuteAuthorized()
        {
            try
            {
                // 获取socket服务 / Obtain socket service.
                SocketService local = SocketService.Instance;
                ServiceLink link = ServiceLink.Instance;
                // The local socket, once: the default mode's way in, and the command dispatch the service link runs
                // through. base.Application (the inherited UIApplication) — qualified to avoid the sibling
                // CEM_RevitMCP.Core.Application IExternalApplication type.
                void StartLocal()
                {
                    if (local.IsRunning) return;
                    local.Initialize(base.Application);
                    local.Start();
                }

                if (local.IsRunning && link.IsRunning)
                {
                    link.Stop();
                    local.Stop();
                    TaskDialog.Show("revitMCP", "Close Server");
                    return;
                }
                bool startedHere = !local.IsRunning;
                if (!startedHere)
                {
                    // Only 'Close Server' closes and only 'Sign in' signs in; a dismissed choice changes nothing.
                    var choice = new TaskDialog("revitMCP")
                    {
                        MainInstruction = "The MCP is on, read-only on this PC; this Revit is not connected to the RevitMCP service.",
                        MainContent = link.EndedBecause ?? "",
                    };
                    choice.AddCommandLink(TaskDialogCommandLinkId.CommandLink1, "Sign in and connect to the service");
                    choice.AddCommandLink(TaskDialogCommandLinkId.CommandLink2, "Close Server");
                    TaskDialogResult picked = choice.Show();
                    if (picked == TaskDialogResult.CommandLink2)
                    {
                        link.Stop();
                        local.Stop();
                        TaskDialog.Show("revitMCP", "Close Server");
                        return;
                    }
                    if (picked != TaskDialogResult.CommandLink1) return;
                }

                string serviceUrl = ServiceAddress.ServiceUrl;
                string token = McpSessionToken.Read();
                string detail = null;
                ConnectedAccount account = null;
                ServiceLink.Outcome outcome = ServiceLink.Outcome.SignInNeeded;
                if (token != null)
                {
                    StartLocal();
                    outcome = link.Start(base.Application, local.Executor, serviceUrl, token, out detail);
                }
                while (outcome == ServiceLink.Outcome.SignInNeeded)
                {
                    LoginWindow.Answer login = LoginWindow.Ask(ServiceAddress.CemApiUrl, detail, out account, out token);
                    if (login == LoginWindow.Answer.Cancel)
                    {
                        if (startedHere) local.Stop();
                        return;
                    }
                    if (login == LoginWindow.Answer.ReadOnly) break;
                    McpSessionToken.Save(token);
                    StartLocal();
                    outcome = link.Start(base.Application, local.Executor, serviceUrl, token, out detail);
                }
                StartLocal();

                TaskDialog.Show("revitMCP", outcome == ServiceLink.Outcome.Connected
                    ? ConnectedAccount.Message(serviceUrl, account)
                    : outcome == ServiceLink.Outcome.Unreachable
                        ? $"Open Server, read-only on this PC: the RevitMCP service at {serviceUrl} is not reachable ({detail})."
                        : "Open Server, read-only on this PC (default mode, not signed in).");
            }
            catch (Exception ex)
            {
                TaskDialog.Show("revitMCP", $"Error: {ex.Message}");
            }
        }
    }
}
