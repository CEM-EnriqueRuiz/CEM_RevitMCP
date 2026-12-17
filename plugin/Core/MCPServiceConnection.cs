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
        //   the RevitMCP service they chose in the window (CEMENGAL/CEM_Workspace#47: NES through the VPN, cem-revitmcp,
        //   or this computer's, cem-revitmcp-local; never the build's), where their Claude Code reaches it with the
        //   tools their CEM role allows. The choice is remembered with the session it signed in for, and a saved session
        //   only ever sits beside the entry it was issued for: it is reused only when service.json names an entry, and
        //   a session of another entry (or of none) is deleted before a new choice is saved.
        // - Cancel: nothing changes.
        // A saved session reconnects without asking, to the remembered service. Pressed again, the command closes both,
        // or offers to sign in when the service link is not on (the default mode, an expired session, or a service that
        // was not reachable): that sign-in opens the window, where the service can be changed.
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

                // A saved session is reused only beside the entry it was issued for (CEMENGAL/CEM_Workspace#47): with no
                // remembered entry (a session saved before #47, or a service.json that cannot be read) it goes, unsent,
                // and the window opens on NES.
                ServiceChoice remembered = ServiceChoiceFile.Read();
                ServiceChoice service = remembered ?? ServiceChoice.Default;
                if (remembered == null) McpSessionToken.Clear();
                string token = remembered != null ? McpSessionToken.Read() : null;
                string detail = null;
                ConnectedAccount account = null;
                ServiceLink.Outcome outcome = ServiceLink.Outcome.SignInNeeded;
                // Only the first press reconnects with the saved session. 'Sign in' opens the window: a saved session whose
                // service is not reachable would otherwise hide the «Servicio» choice for good (CEMENGAL/CEM_Workspace#47).
                if (token != null && startedHere)
                {
                    StartLocal();
                    outcome = link.Start(base.Application, local.Executor, service.ServiceUrl, token, out detail);
                }
                while (outcome == ServiceLink.Outcome.SignInNeeded)
                {
                    LoginWindow.Answer login = LoginWindow.Ask(service, detail, out ServiceChoice chosen, out account, out token);
                    if (login == LoginWindow.Answer.Cancel)
                    {
                        if (startedHere) local.Stop();
                        return;
                    }
                    if (login == LoginWindow.Answer.ReadOnly) break;
                    // A session of another entry (or of none) goes first, and nothing is saved while it cannot; then the
                    // choice, then its session: a session only ever sits beside the entry it was issued for.
                    if (chosen != remembered && !McpSessionToken.Clear())
                    {
                        TaskDialog.Show("revitMCP",
                            $"No se ha conectado: la sesión guardada de otro servicio no se ha podido borrar ({McpSessionToken.FilePath}). " +
                            "Cierra el programa que la tenga abierta y vuelve a pulsar el botón.");
                        if (startedHere) local.Stop();
                        return;
                    }
                    ServiceChoiceFile.Save(chosen);
                    remembered = service = chosen;
                    McpSessionToken.Save(token);
                    StartLocal();
                    outcome = link.Start(base.Application, local.Executor, service.ServiceUrl, token, out detail);
                }
                StartLocal();

                string serviceUrl = service.ServiceUrl;

                TaskDialog.Show("revitMCP", outcome == ServiceLink.Outcome.Connected
                    ? ConnectedAccount.Message(serviceUrl, account, link.ThisRevit)
                    : outcome == ServiceLink.Outcome.Unreachable
                        ? $"Servidor abierto, solo lectura en este equipo: el servicio RevitMCP de {serviceUrl} no responde ({detail}). Vuelve a pulsar el botón para iniciar sesión o para elegir otro servicio."
                        : "Open Server, read-only on this PC (default mode, not signed in).");
            }
            catch (Exception ex)
            {
                TaskDialog.Show("revitMCP", $"Error: {ex.Message}");
            }
        }
    }
}
