// NethTelemetry.cs – BepInEx plugin for SimplePlanes 2 telemetry
// Sends UDP packets (127.0.0.1:5555) at ~100 Hz with 47 fields separated by '|'.
// Only the fields needed (PitchAngle and AltitudeAgl) are filled; the rest are dummy values.

using System;
using System.Net;
using System.Net.Sockets;
using System.Text;
using BepInEx;
using UnityEngine;

namespace NethTelemetry
{
    [BepInPlugin("com.neth.telemetry", "NethTelemetry", "1.0.0")]
    public class TelemetryPlugin : BaseUnityPlugin
    {
        private UdpClient _client;
        private IPEndPoint _endpoint;
        private float _timer;
        private const float SendInterval = 0.01f; // 100 Hz

        private void Awake()
        {
            _endpoint = new IPEndPoint(IPAddress.Parse("127.0.0.1"), 5555);
            _client = new UdpClient();
            _timer = 0f;
            Logger.LogInfo("NethTelemetry plugin loaded – UDP sender ready.");
        }

        private void OnDestroy()
        {
            _client?.Close();
        }

        private void Update()
        {
            _timer += Time.deltaTime;
            if (_timer < SendInterval) return;
            _timer = 0f;

            // Gather data – many fields are placeholders (empty string) except the two we care about.
            string[] fields = new string[47];
            for (int i = 0; i < fields.Length; i++) fields[i] = "0"; // default dummy value
            // PitchAngle – field index 5 (0‑based index 5 corresponds to position 6 in a '|' separated line)
            fields[5] = UnityEngine.Mathf.Round(Input.GetAxis("Mouse Y") * 45f).ToString(); // example placeholder
            // AltitudeAgl – field index 41
            fields[41] = (transform.position.y).ToString("F2");

            string line = string.Join("|", fields);
            byte[] data = Encoding.UTF8.GetBytes(line);
            try
            {
                _client.Send(data, data.Length, _endpoint);
            }
            catch (Exception ex)
            {
                Logger.LogError($"UDP send error: {ex.Message}");
            }
        }
    }
}
