using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;

namespace CEM_RevitMCP.Configuration
{
    /// <summary>
    /// One entry of the sign-in window's «Servicio» list (CEMENGAL/CEM_Workspace#47): a RevitMCP service and the CEM_API
    /// that signs in for it, so the session the person gets is one that service accepts. The list is fixed, two entries,
    /// with no typed address (the user, 2026-12-09): «NES (VPN)», the default, and «Este equipo»
    /// (<see cref="ServiceAddress"/>). The person's choice is remembered per Windows user by
    /// <see cref="Security.ServiceChoiceFile"/>, which keeps only its <see cref="Key"/>.
    /// </summary>
    public sealed class ServiceChoice
    {
        public static readonly ServiceChoice Nes =
            new ServiceChoice("nes", "NES (VPN)", ServiceAddress.NesServiceUrl, ServiceAddress.NesSignInUrl);

        public static readonly ServiceChoice ThisComputer =
            new ServiceChoice("local", "Este equipo", ServiceAddress.ThisComputerServiceUrl, ServiceAddress.ThisComputerSignInUrl);

        private static readonly ReadOnlyCollection<ServiceChoice> Choices = Array.AsReadOnly(new[] { Nes, ThisComputer });

        private ServiceChoice(string key, string label, string serviceUrl, string signInUrl)
        {
            Key = key;
            Label = label;
            ServiceUrl = ServiceAddress.Require(serviceUrl);
            SignInUrl = signInUrl;
        }

        /// <summary>The list, in the window's order: the default first.</summary>
        public static IReadOnlyList<ServiceChoice> All => Choices;

        /// <summary>What the window opens on when no entry is remembered, or the remembered one cannot be read.</summary>
        public static ServiceChoice Default => Nes;

        /// <summary>What the settings file keeps: <c>nes</c> or <c>local</c>.</summary>
        public string Key { get; }

        /// <summary>What the window shows.</summary>
        public string Label { get; }

        /// <summary>The RevitMCP service this Revit attaches to.</summary>
        public string ServiceUrl { get; }

        /// <summary>The CEM_API the window signs in at, for that service.</summary>
        public string SignInUrl { get; }

        /// <summary>The entry whose <see cref="Key"/> is exactly <paramref name="key"/>; null for any other.</summary>
        public static ServiceChoice FromKey(string key)
        {
            foreach (ServiceChoice choice in Choices)
                if (string.Equals(choice.Key, key, StringComparison.Ordinal)) return choice;
            return null;
        }

        public override string ToString() => Label;
    }
}
