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
        // Every text a person reads here is in Spanish (the user, 2026-12-20, CEMENGAL/CEM_Workspace#76).
        private const string Title = "CEM_RevitMCP";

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
        // A saved session reconnects without asking, to the remembered service. Pressed again, the command closes whatever
        // this Revit has, or offers to sign in when it has the local port alone (the default mode, an expired session, or a
        // service that was not reachable): that sign-in opens the window, where the service can be changed.
        // CEMENGAL/CEM_Workspace#76: the local port is the first Revit's. A second one has the service link alone, and
        // closes the same way; with neither, a press signs in, and says so when it is left with neither (ButtonPress).
        //
        // CEMENGAL/CEM_Workspace#68: the window, the files and the link are CEM_CSharpExtended's, shared with the other
        // applications (CemServiceLoginDialog, CemServiceFiles, CemServiceLink through RevitServiceLink). The licence
        // gate, the order of the steps and every text here are Revit's.
        protected override void ExecuteAuthorized()
        {
            try
            {
                // 获取socket服务 / Obtain socket service.
                SocketService local = SocketService.Instance;
                RevitServiceLink link = RevitServiceLink.Instance;
                CemServiceFiles files = link.Files;
                bool portTried = false;
                // The local socket, once per press: the default mode's way in, and the command dispatch the service link
                // runs through. With the port another Revit's, a second try would only load every command again.
                // base.Application (the inherited UIApplication) — qualified to avoid the sibling
                // CEM_RevitMCP.Core.Application IExternalApplication type.
                void StartLocal()
                {
                    if (portTried || local.IsRunning) return;
                    portTried = true;
                    local.Initialize(base.Application);
                    local.Start();
                }

                ButtonStep step = ButtonPress.First(link.IsRunning, local.IsRunning);
                if (step == ButtonStep.Ask)
                {
                    // Only «Cerrar la conexión» closes and only «Iniciar sesión» signs in; a dismissed choice changes nothing.
                    var choice = new TaskDialog(Title)
                    {
                        MainInstruction = "CEM_RevitMCP está abierto en solo lectura",
                        MainContent = $"Este Revit no está conectado con el servicio RevitMCP. {link.NotConnectedBecause}".TrimEnd(),
                    };
                    choice.AddCommandLink(TaskDialogCommandLinkId.CommandLink1, "Iniciar sesión",
                        "Conecta este Revit con el servicio, con las herramientas del rol de su cuenta.");
                    choice.AddCommandLink(TaskDialogCommandLinkId.CommandLink2, "Cerrar la conexión",
                        "Cierra el puerto local: ningún agente podrá usar este Revit.");
                    TaskDialogResult picked = choice.Show();
                    if (picked == TaskDialogResult.CommandLink2) step = ButtonStep.Close;
                    else if (picked != TaskDialogResult.CommandLink1) return;
                }
                if (step == ButtonStep.Close)
                {
                    link.Stop();
                    local.Stop();
                    TaskDialog.Show(Title, ButtonPress.Closed);
                    return;
                }
                bool startedHere = step == ButtonStep.SignIn;

                // A saved session is reused only beside the entry it was issued for (CEMENGAL/CEM_Workspace#47): with no
                // remembered entry (a session saved before #47, or a service.json that cannot be read) it is neither used
                // nor sent, and the window opens on NES. ReadSignIn deletes nothing (CEMENGAL/CEM_Workspace#68): that
                // session stays in its file until the next sign-in, whose SaveSignIn deletes it before saving the new one.
                CemServiceSignIn signIn = files.ReadSignIn();
                CemServiceChoice service = files.ReadChoice() ?? CemServiceChoice.Default;
                CemConnectedAccount account = null;
                CemServiceLinkOutcome outcome = CemServiceLinkOutcome.SignInNeeded;
                // Only the first press reconnects with the saved session. «Iniciar sesión», or a press after a try that did not
                // connect, opens the window: a saved session whose service is not reachable would otherwise hide the
                // «Servicio» choice for good (CEMENGAL/CEM_Workspace#47).
                if (signIn != null && startedHere && link.Detail == null)
                {
                    StartLocal();
                    outcome = link.Start(base.Application, local.Executor, signIn);
                }
                while (outcome == CemServiceLinkOutcome.SignInNeeded)
                {
                    CemServiceLoginResult login = CemServiceLoginDialog.Ask(base.Application.MainWindowHandle, RevitServiceLink.App, service, link.NotConnectedBecause);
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
                        TaskDialog.Show(Title,
                            $"No se ha conectado: la sesión guardada de otro servicio no se ha podido borrar ({ex.Path}). " +
                            "Cierre el programa que la tenga abierta y vuelva a pulsar el botón.");
                        if (startedHere) local.Stop();
                        return;
                    }
                    service = signIn.Service;
                    StartLocal();
                    outcome = link.Start(base.Application, local.Executor, signIn);
                }
                StartLocal();

                string serviceUrl = service.ServiceUrl(RevitServiceLink.App);

                TaskDialog.Show(Title, outcome == CemServiceLinkOutcome.Connected
                    ? CemConnectedAccount.Message(RevitServiceLink.App, serviceUrl, account, link.ThisRevit)
                    : ButtonPress.NotConnected(local.IsRunning, outcome, serviceUrl, link.Detail));
            }
            catch (Exception ex)
            {
                TaskDialog.Show(Title, $"Error: {ex.Message}");
            }
        }
    }
}
