using Autodesk.Revit.Attributes;
using Autodesk.Revit.UI;
using CEM_CSharpExtended.Connection.Service;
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
        //
        // CEMENGAL/CEM_Workspace#68: the window, the files and the link are CEM_CSharpExtended's, shared with the other
        // applications (CemServiceLoginDialog, CemServiceFiles, CemServiceLink through RevitServiceLink). The licence
        // gate, the order of the steps and every text here are Revit's, unchanged.
        protected override void ExecuteAuthorized()
        {
            try
            {
                // 获取socket服务 / Obtain socket service.
                SocketService local = SocketService.Instance;
                RevitServiceLink link = RevitServiceLink.Instance;
                CemServiceFiles files = link.Files;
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
                // remembered entry (a session saved before #47, or a service.json that cannot be read) it is neither used
                // nor sent, and the window opens on NES. ReadSignIn deletes nothing (CEMENGAL/CEM_Workspace#68): that
                // session stays in its file until the next sign-in, whose SaveSignIn deletes it before saving the new one.
                CemServiceSignIn signIn = files.ReadSignIn();
                CemServiceChoice service = files.ReadChoice() ?? CemServiceChoice.Default;
                string detail = null;
                CemConnectedAccount account = null;
                CemServiceLinkOutcome outcome = CemServiceLinkOutcome.SignInNeeded;
                // Only the first press reconnects with the saved session. 'Sign in' opens the window: a saved session whose
                // service is not reachable would otherwise hide the «Servicio» choice for good (CEMENGAL/CEM_Workspace#47).
                if (signIn != null && startedHere)
                {
                    StartLocal();
                    outcome = link.Start(base.Application, local.Executor, signIn);
                    detail = link.Detail;
                }
                while (outcome == CemServiceLinkOutcome.SignInNeeded)
                {
                    CemServiceLoginResult login = CemServiceLoginDialog.Ask(base.Application.MainWindowHandle, RevitServiceLink.App, service, detail);
                    if (login.Answer == CemServiceLoginAnswer.Cancel)
                    {
                        if (startedHere) local.Stop();
                        return;
                    }
                    if (login.Answer == CemServiceLoginAnswer.ReadOnly) break;
                    signIn = login.SignIn;
                    account = login.Account;
                    // A session of another entry (or of none) goes first, and nothing is saved while it cannot; then the
                    // choice, then its session: a session only ever sits beside the entry it was issued for.
                    try
                    {
                        files.SaveSignIn(signIn);
                    }
                    catch (CemSavedSessionInUseException ex)
                    {
                        TaskDialog.Show("revitMCP",
                            $"No se ha conectado: la sesión guardada de otro servicio no se ha podido borrar ({ex.Path}). " +
                            "Cierra el programa que la tenga abierta y vuelve a pulsar el botón.");
                        if (startedHere) local.Stop();
                        return;
                    }
                    service = signIn.Service;
                    StartLocal();
                    outcome = link.Start(base.Application, local.Executor, signIn);
                    detail = link.Detail;
                }
                StartLocal();

                string serviceUrl = service.ServiceUrl(RevitServiceLink.App);

                TaskDialog.Show("revitMCP", outcome == CemServiceLinkOutcome.Connected
                    ? CemConnectedAccount.Message(RevitServiceLink.App, serviceUrl, account, link.ThisRevit)
                    : outcome == CemServiceLinkOutcome.Unreachable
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
