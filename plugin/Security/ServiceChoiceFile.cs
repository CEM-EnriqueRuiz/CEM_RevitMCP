using System;
using System.IO;
using CEM_RevitMCP.Configuration;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace CEM_RevitMCP.Security
{
    /// <summary>
    /// The «Servicio» this Windows user last signed in with (CEMENGAL/CEM_Workspace#47), in
    /// <c>%LOCALAPPDATA%\Cemengal\RevitMCP\service.json</c>: <c>{"service":"nes"}</c> or <c>{"service":"local"}</c>, a
    /// <see cref="ServiceChoice.Key"/> and nothing else, never a token or an address (the addresses stay in
    /// <see cref="ServiceAddress"/>, so editing the file can only pick another entry of the fixed list). It is not a
    /// secret, but it decides where the person's password goes, so it is written like one, by
    /// <see cref="ProtectedTokenFile"/>: atomically, user and SYSTEM only, never through a junction or link, and read only
    /// through the path that writer accepts. A missing, unreadable or unknown file names no entry: the window then opens on
    /// <see cref="ServiceChoice.Default"/>, NES (the user, 2026-12-09), and shows the choice before anyone types a password;
    /// and a saved session, which only ever sits beside the entry it was issued for, is not reused (the command's rule).
    /// </summary>
    public sealed class ServiceChoiceFile : ProtectedTokenFile
    {
        private const string FileName = "service.json";
        private const string ServiceKey = "service";

        // Far above any file this class writes: a larger one was not written by it, and is not read.
        private const long MaxBytes = 1024;

        private ServiceChoiceFile() { }

        public static string FilePath => Path.Combine(Folder, FileName);

        /// <summary>The remembered entry; null when the file names none or cannot be read.</summary>
        public static ServiceChoice Read() => Read(Folder);

        /// <summary>Remembers <paramref name="choice"/>; throws when the file cannot be written safely.</summary>
        public static void Save(ServiceChoice choice) => Save(Folder, choice);

        /// <summary>The file's whole content for <paramref name="choice"/>: its key, nothing else.</summary>
        public static string Text(ServiceChoice choice) =>
            new JObject { [ServiceKey] = (choice ?? throw new ArgumentNullException(nameof(choice))).Key }.ToString(Formatting.None);

        /// <summary>The entry <paramref name="json"/> names; null for anything that is not an object naming a known key.</summary>
        public static ServiceChoice Parse(string json)
        {
            if (string.IsNullOrWhiteSpace(json)) return null;
            try
            {
                return JToken.Parse(json) is JObject settings && settings[ServiceKey] is JValue key && key.Type == JTokenType.String
                    ? ServiceChoice.FromKey((string)key.Value)
                    : null;
            }
            catch (JsonException)
            {
                return null;
            }
        }

        // The folder is a parameter only so tests/plugin/test_service_choice.py can use a scratch one.
        internal static ServiceChoice Read(string folder) => Parse(ReadAccepted(folder, FileName, MaxBytes));

        internal static void Save(string folder, ServiceChoice choice) => Write(folder, FileName, Text(choice));
    }
}
