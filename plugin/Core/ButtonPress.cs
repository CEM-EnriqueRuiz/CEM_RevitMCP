using CEM_CSharpExtended.Connection.Service;

namespace CEM_RevitMCP.Core
{
    /// <summary>What a press of CEM_RevitMCP does first.</summary>
    public enum ButtonStep
    {
        /// <summary>Attached to the service: close everything this Revit has open.</summary>
        Close,

        /// <summary>The local port alone: ask whether to sign in or to close.</summary>
        Ask,

        /// <summary>Nothing open: the local port, if it is free, and the sign-in.</summary>
        SignIn,
    }

    /// <summary>
    /// What a press of CEM_RevitMCP does first, and what it says at the end (CEMENGAL/CEM_Workspace#76). The local port is
    /// the first Revit's, so a second one has the service link alone, or nothing. It names nothing of Revit, so
    /// server/tests/plugin/test_runtime.py runs it; the dialogs and the steps are <see cref="MCPServiceConnection"/>'s.
    /// </summary>
    public static class ButtonPress
    {
        public const string Closed = "Conexión cerrada. Ningún agente puede usar este Revit hasta que se vuelva a pulsar el botón.";

        /// <param name="attached">This Revit is attached to the service, whoever has the local port.</param>
        /// <param name="portOpen">The local port is this Revit's.</param>
        public static ButtonStep First(bool attached, bool portOpen) =>
            attached ? ButtonStep.Close : portOpen ? ButtonStep.Ask : ButtonStep.SignIn;

        /// <summary>What to tell the person when the press did not attach this Revit to the service.</summary>
        /// <param name="portOpen">The local port is this Revit's.</param>
        /// <param name="outcome">How the last try ended; <see cref="CemServiceLinkOutcome.SignInNeeded"/> when nobody signed in.</param>
        /// <param name="serviceUrl">The service's address.</param>
        /// <param name="detail">Why it could not be reached.</param>
        public static string NotConnected(bool portOpen, CemServiceLinkOutcome outcome, string serviceUrl, string detail)
        {
            bool unreachable = outcome == CemServiceLinkOutcome.Unreachable;
            string why = unreachable ? $"el servicio RevitMCP de {serviceUrl} no responde ({detail})" : "no se ha iniciado sesión";
            string next = unreachable ? "Vuelva a pulsar el botón para iniciar sesión o para elegir otro servicio."
                : portOpen ? "Los agentes de este equipo pueden consultar el modelo, pero no cambiarlo."
                : "Vuelva a pulsar el botón para iniciar sesión.";
            return portOpen
                ? $"Puerto local abierto, solo lectura: {why}. {next}"
                : $"Este Revit no está conectado, ni con el servicio RevitMCP ni por el puerto local: {why}, y el puerto local no se ha podido abrir, normalmente porque lo tiene otro Revit. {next}";
        }
    }
}
