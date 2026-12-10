using System;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using CEM_CSharpExtended.Api;
using CEM_RevitMCP.Configuration;

namespace CEM_RevitMCP.UI
{
    /// <summary>
    /// The CEM_RevitMCP command's login (CEMENGAL/CEM_Workspace#21): the person's CEM account, email and password,
    /// checked by CEM_API's own login (<see cref="CemApiClient.LoginAsync"/>). Its session token is what this Revit
    /// attaches to the RevitMCP service with, and what the person's Claude Code calls the service with. The password is never
    /// kept or logged. Beside it, the default mode (the user, 2026-11-30): no CEM account, this PC only and read-only, the
    /// local socket the RevitAuth licence opened (<c>cem-revitmcp-default</c>). Above the account, the «Servicio» to sign in
    /// for (CEMENGAL/CEM_Workspace#47): a fixed list of two (<see cref="ServiceChoice"/>), never a typed address, each a
    /// service and the CEM_API that signs in for it, so the sign-in follows the choice and never the build.
    /// </summary>
    public sealed class LoginWindow : Window
    {
        private readonly ComboBox _service = new ComboBox { IsEditable = false, ItemsSource = ServiceChoice.All, Margin = new Thickness(0, 4, 0, 2), Padding = new Thickness(4) };
        private readonly TextBlock _where = new TextBlock { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 10), Opacity = 0.7 };
        private readonly TextBox _email = new TextBox { Margin = new Thickness(0, 4, 0, 10), Padding = new Thickness(4) };
        private readonly PasswordBox _password = new PasswordBox { Margin = new Thickness(0, 4, 0, 10), Padding = new Thickness(4) };
        private readonly TextBlock _message = new TextBlock { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 10) };
        private readonly Button _signIn = new Button { Content = "Iniciar sesión", IsDefault = true, MinWidth = 110, Padding = new Thickness(8, 3, 8, 3) };
        private readonly Button _readOnly = new Button { Content = "Por defecto (solo lectura)", MinWidth = 110, Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(8, 3, 8, 3) };
        private Answer _answer = Answer.Cancel;

        private LoginWindow(ServiceChoice service, string reason)
        {
            _service.SelectedItem = service ?? ServiceChoice.Default;
            Title = "CEM_RevitMCP: iniciar sesión";
            Width = 500;
            SizeToContent = SizeToContent.Height;
            ResizeMode = ResizeMode.NoResize;
            WindowStartupLocation = WindowStartupLocation.CenterScreen;

            var cancel = new Button { Content = "Cancelar", IsCancel = true, MinWidth = 90, Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(8, 3, 8, 3) };
            var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
            buttons.Children.Add(_signIn);
            buttons.Children.Add(_readOnly);
            buttons.Children.Add(cancel);

            var panel = new StackPanel { Margin = new Thickness(16) };
            panel.Children.Add(new TextBlock
            {
                Text = "Conecta este Revit con el servicio RevitMCP de Cemengal con tu cuenta de CEM: tendrás las herramientas de tu rol. " +
                       "Por defecto, sin cuenta: solo lectura y solo desde este equipo.",
                TextWrapping = TextWrapping.Wrap,
                Margin = new Thickness(0, 0, 0, 12),
            });
            panel.Children.Add(new TextBlock { Text = "Servicio" });
            panel.Children.Add(_service);
            panel.Children.Add(_where);
            panel.Children.Add(new TextBlock { Text = "Email" });
            panel.Children.Add(_email);
            panel.Children.Add(new TextBlock { Text = "Contraseña" });
            panel.Children.Add(_password);
            if (!string.IsNullOrEmpty(reason)) _message.Text = reason;
            panel.Children.Add(_message);
            panel.Children.Add(buttons);
            Content = panel;

            _service.SelectionChanged += (sender, e) => ShowWhere();
            ShowWhere();
            _signIn.Click += OnSignIn;
            _readOnly.Click += (sender, e) => { _answer = Answer.ReadOnly; DialogResult = true; };
            Loaded += (sender, e) => _email.Focus();
        }

        /// <summary>What the person chose: nothing (cancel), the default read-only mode, or their CEM account.</summary>
        public enum Answer { Cancel, ReadOnly, SignedIn }

        /// <summary>The «Servicio» the person signed in for, or null.</summary>
        public ServiceChoice Chosen { get; private set; }

        /// <summary>The session token of the account the person signed in with, or null.</summary>
        public string Token { get; private set; }

        /// <summary>That account and its role, from CEM_API's /auth/me; null when it could not be read.</summary>
        public ConnectedAccount Account { get; private set; }

        /// <summary>
        /// Shows the dialog with <paramref name="service"/> chosen; when the answer is SignedIn, <paramref name="chosen"/> is
        /// the «Servicio» the person signed in for, <paramref name="token"/> the new session token, which that service
        /// accepts, and <paramref name="account"/> its account (or null when /auth/me could not be read), else all three
        /// are null.
        /// </summary>
        public static Answer Ask(ServiceChoice service, string reason, out ServiceChoice chosen, out ConnectedAccount account, out string token)
        {
            var window = new LoginWindow(service, reason);
            Answer answer = window.ShowDialog() == true ? window._answer : Answer.Cancel;
            chosen = answer == Answer.SignedIn ? window.Chosen : null;
            token = answer == Answer.SignedIn ? window.Token : null;
            account = answer == Answer.SignedIn ? window.Account : null;
            return answer;
        }

        private ServiceChoice Selected => _service.SelectedItem as ServiceChoice ?? ServiceChoice.Default;

        // Where the chosen entry goes, before anyone types a password.
        private void ShowWhere() =>
            _where.Text = $"Servicio en {Selected.ServiceUrl}; inicio de sesión en {Selected.SignInUrl}.";

        // The signed-in account and its role (CEMENGAL/CEM_Workspace#21), through CemApiClient's own call for it,
        // GetMeAsync: no CEM_API route is spelled here (root 0023). The sign-in stands without it: the "connected"
        // dialog then names the session instead.
        private static async Task<ConnectedAccount> MeAsync(CemApiClient client)
        {
            try
            {
                return ConnectedAccount.FromMe(await client.GetMeAsync());
            }
            catch (CemApiException)
            {
                return null;
            }
        }

        private async void OnSignIn(object sender, RoutedEventArgs e)
        {
            string email = _email.Text.Trim();
            if (email.Length == 0 || _password.SecurePassword.Length == 0)
            {
                _message.Text = "Escribe tu email y tu contraseña.";
                return;
            }

            // The entry is read once and held while the sign-in runs: the session and the service it is for stay a pair.
            ServiceChoice service = Selected;
            _signIn.IsEnabled = false;
            _service.IsEnabled = false;
            _message.Text = "Comprobando…";
            try
            {
                using (var client = new CemApiClient(service.SignInUrl))
                {
                    string refused = await client.LoginAsync(email, _password.Password);
                    if (refused != null)
                    {
                        _message.Text = refused;
                        return;
                    }
                    Token = client.AccessToken;
                    Account = await MeAsync(client);
                }
                Chosen = service;
                _answer = Answer.SignedIn;
                DialogResult = true;
            }
            catch (Exception ex)
            {
                _message.Text = ex.Message;
            }
            finally
            {
                _password.Clear();
                _signIn.IsEnabled = true;
                _service.IsEnabled = true;
            }
        }
    }
}
