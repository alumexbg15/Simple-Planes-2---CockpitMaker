using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Text;
using BepInEx;
using BepInEx.Unity.Mono;
using Unity.Collections;
using UnityEngine;
using UnityEngine.Rendering;

namespace Neth.SimplePlanes2
{
    [BepInPlugin("com.neth.telemetry", "Neth Telemetry", "8.1.0")]
    public class TelemetryPlugin : BaseUnityPlugin
    {
        private const float UPDATE_INTERVAL = 0.01f; // ~100 Hz

        private UdpClient _udpClient;
        private IPEndPoint _remoteEndPoint;
        private float _nextUpdate;
        private float _nextSearch;
        private float _nextContactsUpdate;
        private float _nextNetScan;
        private float _mapExportAt;
        private bool _mapExportedForSession;

        private Component _cachedAircraftCore;
        private Rigidbody _cachedRigidbody;
        private string _cachedName = "Unknown";
        private Vector3 _lastAngularVel = Vector3.zero;
        private float _lastFuel = -1f;
        private int _packetId;
        private string _cachedContactsStr = "";
        private readonly List<Component> _remoteNetAircrafts = new List<Component>();

        private float _worldOriginX = -7500f;
        private float _worldOriginZ = -7500f;
        private float _worldSizeX = 15000f;
        private float _worldSizeZ = 15000f;

        private readonly StringBuilder _sb = new StringBuilder(1024);
        private readonly char[] _agChars = new char[8];
        private readonly Dictionary<string, MemberInfo> _memberCache = new Dictionary<string, MemberInfo>();

        // Cámara en vivo de otro jugador (control UDP 5557 -> streaming UDP 5556, miniatura 112x84 8-bit grises)
        private const int CAM_W = 112;
        private const int CAM_H = 84;
        private const int CAM_CHUNK_BYTES = 4704; // 42 filas * 112 px * 1 B = 4704 B (2 paquetes/frame)
        private UdpClient _cmdClient;
        private IPEndPoint _camEndPoint;
        private float _camActiveUntil;
        private float _lastCamTime;
        private float _nextCamErrLog;
        private int _camPlayerIdx;
        private int _camPovMode;
        private ushort _camFrameId;
        private GameObject _camObj;
        private Camera _cam;
        private RenderTexture _camRt;
        private bool _camReadbackPending;
        private float _camReadbackStartTime;
        private readonly byte[] _camGray8 = new byte[CAM_W * CAM_H];
        private readonly byte[] _camPacketBuf = new byte[64 + CAM_CHUNK_BYTES];

        private void Awake()
        {
            try
            {
                _remoteEndPoint = new IPEndPoint(IPAddress.Loopback, 5555);
                _udpClient = new UdpClient();
                Logger.LogInfo("NETH TELEMETRY 8.0.0 - NAV + MAP EXPORT READY");
            }
            catch (Exception ex)
            {
                Logger.LogError("UDP Init Error: " + ex.Message);
            }
            try
            {
                _camEndPoint = new IPEndPoint(IPAddress.Loopback, 5556);
                _cmdClient = new UdpClient(5557);
                _cmdClient.Client.Blocking = false;
            }
            catch (Exception ex)
            {
                Logger.LogWarning("Cam CMD UDP 5557 skipped: " + ex.Message);
            }
        }

        private void OnDestroy()
        {
            try { _udpClient?.Close(); } catch { }
            try { _cmdClient?.Close(); } catch { }
            DestroyCamResources();
        }

        private void Update()
        {
            PollCameraCommands();
            float now = Time.time;
            if (now < _nextUpdate) return;
            _nextUpdate = now + UPDATE_INTERVAL;
            ProcessTelemetry();
        }

        private void ProcessTelemetry()
        {
            float now = Time.time;

            if (_cachedAircraftCore == null)
            {
                _mapExportedForSession = false;
                if (now >= _nextSearch)
                {
                    _nextSearch = now + 0.5f;
                    FindLocalAircraft();
                    if (_cachedAircraftCore != null)
                    {
                        _mapExportAt = now + 2.0f;
                    }
                }
            }

            if (_cachedAircraftCore == null)
            {
                _lastFuel = -1f;
                return;
            }

            if (!_mapExportedForSession && now >= _mapExportAt)
            {
                _mapExportedForSession = true;
                try
                {
                    ExportWorldMap();
                }
                catch (Exception ex)
                {
                    Logger.LogWarning("Map export skipped: " + ex.Message);
                }
            }

            try
            {
                object controls = GetPropObj(_cachedAircraftCore, "Controls");
                Vector3 pos = GetPropV3(_cachedAircraftCore, "Position");
                Vector3 vel = GetPropV3(_cachedAircraftCore, "Velocity");
                Vector3 acc = GetPropV3(_cachedAircraftCore, "Acceleration");
                Vector3 angVel = GetPropV3(_cachedAircraftCore, "AngularVelocity");
                Vector3 angAcc = (angVel - _lastAngularVel) / UPDATE_INTERVAL;
                _lastAngularVel = angVel;

                Vector3 globalPos = GetPropV3(_cachedAircraftCore, "GlobalPosition");
                if (globalPos == Vector3.zero && pos != Vector3.zero)
                {
                    globalPos = pos;
                }

                float ias = GetPropF(_cachedAircraftCore, "IAS");
                float alt = GetPropF(_cachedAircraftCore, "Altitude");
                float pitchAngle = GetPropF(_cachedAircraftCore, "PitchAngle");
                float rollAngle = GetPropF(_cachedAircraftCore, "RollAngle");
                float heading = GetPropF(_cachedAircraftCore, "Heading");
                float gForce = GetPropF(_cachedAircraftCore, "GForce");
                float aoa = GetPropF(_cachedAircraftCore, "AngleOfAttack");
                float aos = GetPropF(_cachedAircraftCore, "AngleOfSlip");
                float gs = GetPropF(_cachedAircraftCore, "GS");
                float altAgl = GetPropF(_cachedAircraftCore, "AltitudeAgl");

                _sb.Length = 0;
                _sb.Append(++_packetId).Append('|');                           // 0
                _sb.Append(_cachedName).Append('|');                           // 1
                _sb.Append(now.ToString("F3", CultureInfo.InvariantCulture)).Append('|'); // 2
                _sb.Append(FmtF(ias)).Append('|');                             // 3
                _sb.Append(FmtF(alt)).Append('|');                             // 4
                _sb.Append(FmtF(pitchAngle)).Append('|');                      // 5
                _sb.Append(FmtF(rollAngle)).Append('|');                       // 6
                _sb.Append(FmtF(heading)).Append('|');                         // 7
                _sb.Append(FmtF(gForce)).Append('|');                          // 8
                _sb.Append(FmtF(aoa)).Append('|');                             // 9
                _sb.Append(FmtF(aos)).Append('|');                             // 10
                _sb.Append(FmtV3(pos)).Append('|');                            // 11
                _sb.Append(FmtV3(vel)).Append('|');                            // 12
                _sb.Append(FmtV3(acc)).Append('|');                            // 13
                _sb.Append(FmtV3P(angVel)).Append('|');                        // 14
                _sb.Append(FmtV3P(angAcc)).Append('|');                        // 15

                _sb.AppendFormat(
                    CultureInfo.InvariantCulture,
                    "{0:F1},{1:F1},{2:F1}|",
                    GetPropF(_cachedAircraftCore, "PitchRate"),
                    GetPropF(_cachedAircraftCore, "RollRate"),
                    GetPropF(_cachedAircraftCore, "YawRate")
                );                                                             // 16

                if (controls != null)
                {
                    _sb.Append(FmtF2(GetPropF(controls, "Throttle"))).Append('|'); // 17
                    _sb.Append(FmtF2(GetPropF(controls, "Pitch"))).Append('|');    // 18
                    _sb.Append(FmtF2(GetPropF(controls, "Roll"))).Append('|');     // 19
                    _sb.Append(FmtF2(GetPropF(controls, "Yaw"))).Append('|');      // 20
                    _sb.Append(FmtF2(GetPropF(controls, "Brake"))).Append('|');    // 21
                    _sb.Append(FmtF2(GetPropF(controls, "Flaps"))).Append('|');    // 22
                    _sb.Append(FmtF2(GetPropF(controls, "Trim"))).Append('|');     // 23
                    for (int i = 0; i < 8; i++)
                    {
                        _agChars[i] = GetPropBool(controls, "Activate" + (i + 1)) ? '1' : '0';
                    }
                    _sb.Append(_agChars).Append('|');                              // 24
                }
                else
                {
                    _sb.Append("0|0|0|0|0|0|0|00000000|");
                }

                float fuel = GetPropF(_cachedAircraftCore, "Fuel");
                float fuelCap = GetPropF(_cachedAircraftCore, "FuelCapacity");
                _sb.Append(FmtF2(fuel)).Append('|');                               // 25
                _sb.Append(FmtF2(fuelCap)).Append('|');                            // 26

                if (_cachedRigidbody != null)
                {
                    _sb.Append(FmtF(_cachedRigidbody.mass)).Append('|');           // 27
                }
                else
                {
                    object com = GetPropObj(_cachedAircraftCore, "CenterOfMass");
                    _sb.Append(com != null ? FmtF(GetPropF(com, "LoadedMass")) : "0.000").Append('|');
                }

                _sb.Append(FmtF2(GetPropF(_cachedAircraftCore, "Damage"))).Append('|');                  // 28
                _sb.Append(FmtF2(GetPropF(_cachedAircraftCore, "TotalDragForceMagnitude"))).Append('|'); // 29
                _sb.Append(FmtF(GetPropF(_cachedAircraftCore, "Rpm1"))).Append('|');                     // 30
                _sb.Append(FmtF(GetPropF(_cachedAircraftCore, "Rpm2"))).Append('|');                     // 31
                _sb.Append(FmtF(GetPropF(_cachedAircraftCore, "Rpm3"))).Append('|');                     // 32
                _sb.Append(FmtF(GetPropF(_cachedAircraftCore, "Rpm4"))).Append('|');                     // 33

                object atmo = GetPropObj(_cachedAircraftCore, "AtmosphereSample");
                float airDensity = atmo != null ? GetPropF(atmo, "AirDensity") : 0f;
                float temp = atmo != null ? GetPropF(atmo, "Temperature") : 0f;
                float speedOfSound = atmo != null ? GetPropF(atmo, "SpeedOfSound") : 340.29f;
                if (speedOfSound < 1f) speedOfSound = 340.29f;

                _sb.Append(atmo != null ? FmtF2(airDensity) : "0.000").Append('|'); // 34
                _sb.Append(atmo != null ? FmtF2(temp) : "0.000").Append('|');       // 35

                if (controls != null)
                {
                    _sb.Append(GetPropBool(controls, "LandingGearDown") ? "1|" : "0|"); // 36
                    _sb.Append(GetPropBool(controls, "ParkingBrake") ? "1|" : "0|");    // 37
                    _sb.Append(FmtF2(GetPropF(controls, "Vtol"))).Append('|');          // 38
                }
                else
                {
                    _sb.Append("0|0|0.000|");
                }

                float speedMag = vel.magnitude;
                float mach = speedMag / speedOfSound;
                float dynPress = 0.5f * airDensity * speedMag * speedMag;
                float fuelDelta = (_lastFuel >= 0f) ? (_lastFuel - fuel) : 0f;
                _lastFuel = fuel;

                _sb.Append(FmtF(speedMag)).Append('|');                            // 39
                _sb.Append(FmtF(mach)).Append('|');                                // 40
                _sb.Append(FmtF(altAgl)).Append('|');                              // 41
                _sb.Append(FmtF(vel.y)).Append('|');                               // 42
                _sb.Append(FmtF(fuelDelta)).Append('|');                           // 43
                _sb.Append(GetPropBool(_cachedAircraftCore, "CriticallyDamaged") ? "1|" : "0|"); // 44
                _sb.Append(FmtF(speedOfSound)).Append('|');                        // 45
                _sb.Append(FmtF(dynPress)).Append('|');                            // 46

                // --- Nuevos campos de Navegación y Estado (47..55) ---
                _sb.Append(globalPos.x.ToString("F2", CultureInfo.InvariantCulture)).Append('|'); // 47: Global X (m)
                _sb.Append(globalPos.z.ToString("F2", CultureInfo.InvariantCulture)).Append('|'); // 48: Global Z (m)
                _sb.Append(FmtF(gs)).Append('|');                                                // 49: Ground Speed (m/s)
                _sb.Append(_worldOriginX.ToString("F1", CultureInfo.InvariantCulture)).Append('|'); // 50
                _sb.Append(_worldOriginZ.ToString("F1", CultureInfo.InvariantCulture)).Append('|'); // 51
                _sb.Append(_worldSizeX.ToString("F1", CultureInfo.InvariantCulture)).Append('|');   // 52
                _sb.Append(_worldSizeZ.ToString("F1", CultureInfo.InvariantCulture)).Append('|');   // 53

                int warnState = 0;
                object ts = GetPropObj(_cachedAircraftCore, "TargetingSystem");
                if (ts != null)
                {
                    object ws = GetPropObj(ts, "CurrentWarningState");
                    if (ws != null) warnState = Convert.ToInt32(ws);
                }
                _sb.Append(warnState).Append('|');                                 // 54: WarningState (0/1/2)

                bool grounded = altAgl < 2.2f && gs < 90f;
                _sb.Append(grounded ? '1' : '0').Append('|');                      // 55: Grounded (aprox)

                if (now >= _nextContactsUpdate)
                {
                    _nextContactsUpdate = now + 0.12f;
                    _cachedContactsStr = BuildContactsString(now, globalPos);
                }
                _sb.Append(_cachedContactsStr);                                     // 56: Contactos (Jugadores + Air/Ground)

                SendUdp(_sb.ToString());
                if (now < _camActiveUntil)
                {
                    UpdatePlayerCamera(now, globalPos);
                }
            }
            catch
            {
                _cachedAircraftCore = null;
                _cachedRigidbody = null;
                _memberCache.Clear();
            }
        }

        private void ExportWorldMap()
        {
            string outDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Ecosistema_ButtonBox_SP2",
                "sp2_map"
            );
            Directory.CreateDirectory(outDir);

            float seaLevel = 0f;
            float heightOffset = 0f;
            float heightRange = 1000f;
            Texture2D heightTex = null;
            Texture2D minimapTex = null;

            Type gameWorldType = FindType("Assets.Scripts.GameWorld");
            if (gameWorldType != null)
            {
                object gw = GetStaticProp(gameWorldType, "Instance");
                if (gw != null)
                {
                    seaLevel = GetPropF(gw, "SeaLevel");
                }
            }

            Type windHmType = FindType("Assets.Scripts.Environment.Wind.WindHeightmapSource");
            if (windHmType != null)
            {
                object whm = GetStaticProp(windHmType, "Instance");
                if (whm != null)
                {
                    Vector2 wo = GetPropV2(whm, "WorldOrigin");
                    Vector2 ws = GetPropV2(whm, "WorldSize");
                    if (ws.x > 100f && ws.y > 100f)
                    {
                        _worldOriginX = wo.x;
                        _worldOriginZ = wo.y;
                        _worldSizeX = ws.x;
                        _worldSizeZ = ws.y;
                    }
                    heightTex = GetPropObj(whm, "HeightmapTexture") as Texture2D;
                    float ho = GetPropF(whm, "_heightOffsetASL");
                    float hr = GetPropF(whm, "_heightRange");
                    if (hr > 1f) heightRange = hr;
                    heightOffset = ho;
                }
            }

            Type minimapType = FindType("Assets.Scripts.Flight.Gui.Minimap.MinimapScript");
            if (minimapType != null)
            {
                var mmObjs = Resources.FindObjectsOfTypeAll(minimapType);
                if (mmObjs != null && mmObjs.Length > 0)
                {
                    object mm = mmObjs[0];
                    minimapTex = GetPropObj(mm, "MapTexture") as Texture2D;
                }
            }

            bool hasHeightmap = false;
            int outW = 0, outH = 0;

            if (heightTex != null)
            {
                hasHeightmap = ExportHeightmapBmp(
                    heightTex,
                    seaLevel,
                    heightOffset,
                    heightRange,
                    Path.Combine(outDir, "sp2_heightmap.bmp"),
                    out outW,
                    out outH
                );
            }

            bool hasMinimap = false;
            if (minimapTex != null)
            {
                hasMinimap = ExportTextureBmp(minimapTex, Path.Combine(outDir, "sp2_minimap.bmp"));
            }

            // Exportar ubicaciones / aeropuertos
            var locations = new List<string>();
            Type slmType = FindType("Assets.Scripts.Flight.StartLocations.StartLocationManagerScript");
            if (slmType != null)
            {
                var slms = Resources.FindObjectsOfTypeAll(slmType);
                if (slms != null && slms.Length > 0)
                {
                    object locEnum = GetPropObj(slms[0], "Locations");
                    if (locEnum is IEnumerable enumerable)
                    {
                        foreach (object loc in enumerable)
                        {
                            if (loc == null) continue;
                            string dname = (GetPropObj(loc, "DisplayName") as string) ?? "";
                            if (string.IsNullOrWhiteSpace(dname)) continue;
                            Vector3 p = GetPropV3(loc, "Position");
                            bool isRunway = GetPropBool(loc, "IsRunwayTakeoff");
                            string clean = dname.Replace("\\", "\\\\").Replace("\"", "\\\"");
                            locations.Add(string.Format(
                                CultureInfo.InvariantCulture,
                                "    {{\"name\": \"{0}\", \"x\": {1:F1}, \"z\": {2:F1}, \"runway\": {3}}}",
                                clean, p.x, p.z, isRunway ? "true" : "false"
                            ));
                        }
                    }
                }
            }

            var json = new StringBuilder();
            json.AppendLine("{");
            json.AppendFormat(CultureInfo.InvariantCulture, "  \"worldOriginX\": {0:F2},\n", _worldOriginX);
            json.AppendFormat(CultureInfo.InvariantCulture, "  \"worldOriginZ\": {0:F2},\n", _worldOriginZ);
            json.AppendFormat(CultureInfo.InvariantCulture, "  \"worldSizeX\": {0:F2},\n", _worldSizeX);
            json.AppendFormat(CultureInfo.InvariantCulture, "  \"worldSizeZ\": {0:F2},\n", _worldSizeZ);
            json.AppendFormat(CultureInfo.InvariantCulture, "  \"seaLevel\": {0:F2},\n", seaLevel);
            json.AppendFormat(CultureInfo.InvariantCulture, "  \"mapWidth\": {0},\n", outW);
            json.AppendFormat(CultureInfo.InvariantCulture, "  \"mapHeight\": {0},\n", outH);
            json.AppendFormat(CultureInfo.InvariantCulture, "  \"hasHeightmap\": {0},\n", hasHeightmap ? "true" : "false");
            json.AppendFormat(CultureInfo.InvariantCulture, "  \"hasMinimap\": {0},\n", hasMinimap ? "true" : "false");
            json.AppendLine("  \"northUp\": true,");
            json.AppendLine("  \"locations\": [");
            for (int i = 0; i < locations.Count; i++)
            {
                json.Append(locations[i]);
                json.AppendLine(i < locations.Count - 1 ? "," : "");
            }
            json.AppendLine("  ]");
            json.AppendLine("}");
            File.WriteAllText(Path.Combine(outDir, "sp2_map.json"), json.ToString(), new UTF8Encoding(false));

            Logger.LogInfo($"Map exported to {outDir}: {outW}x{outH}, {locations.Count} locations, origin=({_worldOriginX},{_worldOriginZ}) size=({_worldSizeX},{_worldSizeZ})");
        }

        private bool ExportHeightmapBmp(
            Texture2D tex,
            float seaLevel,
            float heightOffset,
            float heightRange,
            string bmpPath,
            out int outW,
            out int outH)
        {
            outW = 0;
            outH = 0;
            Color[] src = TryReadTexturePixels(tex, out int srcW, out int srcH);
            if (src == null || srcW <= 0 || srcH <= 0) return false;

            const int targetMax = 512;
            outW = Math.Min(targetMax, srcW);
            outH = Math.Min(targetMax, srcH);

            byte[] rgb = new byte[outW * outH * 3];
            for (int y = 0; y < outH; y++)
            {
                // HeightmapTexture en WindHeightmapSource tiene sy=0 en el Norte (EvaluateSlopeWind hace uv.y = 1 - uv.y),
                // mientras que el BMP se escribe bottom-up (y=0 Sur -> y=outH-1 Norte).
                int sy = Math.Min(srcH - 1, (int)((long)(outH - 1 - y) * srcH / outH));
                int syUp = Math.Max(0, sy - 1);
                for (int x = 0; x < outW; x++)
                {
                    int sx = Math.Min(srcW - 1, (int)((long)x * srcW / outW));
                    int sxRight = Math.Min(srcW - 1, sx + 1);

                    float h0 = heightOffset + src[sy * srcW + sx].r * heightRange;
                    float hR = heightOffset + src[sy * srcW + sxRight].r * heightRange;
                    float hU = heightOffset + src[syUp * srcW + sx].r * heightRange;

                    byte r, g, b;
                    float asl = h0 - seaLevel;
                    if (asl <= 0.6f)
                    {
                        // Océano / costa poco profunda
                        float depth = Mathf.Clamp01(-asl / 80f);
                        r = (byte)(18 - depth * 12);
                        g = (byte)(78 - depth * 44);
                        b = (byte)(145 - depth * 65);
                    }
                    else
                    {
                        float t = Mathf.Clamp01(asl / 900f);
                        if (asl < 8f)
                        {
                            // Costa / playa
                            r = 186; g = 176; b = 132;
                        }
                        else if (t < 0.35f)
                        {
                            float k = t / 0.35f;
                            r = (byte)(44 + k * 42);
                            g = (byte)(118 + k * 20);
                            b = (byte)(52 + k * 8);
                        }
                        else if (t < 0.72f)
                        {
                            float k = (t - 0.35f) / 0.37f;
                            r = (byte)(86 + k * 68);
                            g = (byte)(138 - k * 28);
                            b = (byte)(60 + k * 22);
                        }
                        else
                        {
                            float k = (t - 0.72f) / 0.28f;
                            r = (byte)(154 + k * 86);
                            g = (byte)(110 + k * 130);
                            b = (byte)(82 + k * 158);
                        }

                        // Sombreado ligero de relieve (NW)
                        float slope = Mathf.Clamp((h0 - hR) + (h0 - hU), -30f, 30f) / 30f;
                        float shade = 1.0f + slope * 0.25f;
                        r = (byte)Mathf.Clamp(r * shade, 0, 255);
                        g = (byte)Mathf.Clamp(g * shade, 0, 255);
                        b = (byte)Mathf.Clamp(b * shade, 0, 255);
                    }

                    int idx = (y * outW + x) * 3;
                    rgb[idx] = b;
                    rgb[idx + 1] = g;
                    rgb[idx + 2] = r;
                }
            }

            WriteBmp24(bmpPath, outW, outH, rgb);
            return true;
        }

        private bool ExportTextureBmp(Texture2D tex, string bmpPath)
        {
            Color[] src = TryReadTexturePixels(tex, out int srcW, out int srcH);
            if (src == null || srcW <= 0 || srcH <= 0) return false;
            const int targetMax = 512;
            int outW = Math.Min(targetMax, srcW);
            int outH = Math.Min(targetMax, srcH);
            byte[] rgb = new byte[outW * outH * 3];
            for (int y = 0; y < outH; y++)
            {
                int sy = Math.Min(srcH - 1, (int)((long)y * srcH / outH));
                for (int x = 0; x < outW; x++)
                {
                    int sx = Math.Min(srcW - 1, (int)((long)x * srcW / outW));
                    Color c = src[sy * srcW + sx];
                    int idx = (y * outW + x) * 3;
                    rgb[idx] = (byte)Mathf.Clamp(c.b * 255f, 0, 255);
                    rgb[idx + 1] = (byte)Mathf.Clamp(c.g * 255f, 0, 255);
                    rgb[idx + 2] = (byte)Mathf.Clamp(c.r * 255f, 0, 255);
                }
            }
            WriteBmp24(bmpPath, outW, outH, rgb);
            return true;
        }

        private static Color[] TryReadTexturePixels(Texture2D tex, out int w, out int h)
        {
            w = tex.width;
            h = tex.height;
            try
            {
                return tex.GetPixels();
            }
            catch
            {
                try
                {
                    RenderTexture rt = RenderTexture.GetTemporary(w, h, 0, RenderTextureFormat.Default, RenderTextureReadWrite.Linear);
                    Graphics.Blit(tex, rt);
                    RenderTexture prev = RenderTexture.active;
                    RenderTexture.active = rt;
                    Texture2D copy = new Texture2D(w, h, TextureFormat.RGBA32, false);
                    copy.ReadPixels(new Rect(0, 0, w, h), 0, 0);
                    copy.Apply();
                    RenderTexture.active = prev;
                    RenderTexture.ReleaseTemporary(rt);
                    Color[] px = copy.GetPixels();
                    UnityEngine.Object.Destroy(copy);
                    return px;
                }
                catch
                {
                    return null;
                }
            }
        }

        private static void WriteBmp24(string path, int w, int h, byte[] bgrBottomUp)
        {
            int rowStride = (w * 3 + 3) & ~3;
            int imageSize = rowStride * h;
            int fileSize = 54 + imageSize;
            using var fs = new FileStream(path, FileMode.Create, FileAccess.Write);
            using var bw = new BinaryWriter(fs);
            bw.Write((byte)'B'); bw.Write((byte)'M');
            bw.Write(fileSize);
            bw.Write(0);
            bw.Write(54);
            bw.Write(40);
            bw.Write(w);
            bw.Write(h);
            bw.Write((short)1);
            bw.Write((short)24);
            bw.Write(0);
            bw.Write(imageSize);
            bw.Write(2835);
            bw.Write(2835);
            bw.Write(0);
            bw.Write(0);
            byte[] pad = new byte[4];
            int padLen = rowStride - w * 3;
            for (int y = 0; y < h; y++)
            {
                bw.Write(bgrBottomUp, y * w * 3, w * 3);
                if (padLen > 0) bw.Write(pad, 0, padLen);
            }
        }

        private string BuildContactsString(float now, Vector3 localGlobalPos)
        {
            var items = new List<(float dist2, string text)>();
            var playerPositions = new List<Vector2>();

            try
            {
                if (now >= _nextNetScan)
                {
                    _nextNetScan = now + 1.0f;
                    _remoteNetAircrafts.Clear();
                    foreach (Component c in Resources.FindObjectsOfTypeAll<Component>())
                    {
                        if (c != null && c.GetType().FullName == "Assets.Scripts.Multiplayer.NetworkAircraftScript")
                        {
                            _remoteNetAircrafts.Add(c);
                        }
                    }
                }

                foreach (Component netComp in _remoteNetAircrafts)
                {
                    if (netComp == null) continue;
                    Component ac = GetPropObj(netComp, "AircraftScript") as Component;
                    if (ac == null || ac == _cachedAircraftCore) continue;
                    Vector3 gp = GetPropV3(ac, "GlobalPosition");
                    float hdg = GetPropF(ac, "Heading");
                    float agl = GetPropF(ac, "AltitudeAgl");
                    float gs = GetPropF(ac, "GS");
                    string tag = (agl > 4f || gs > 18f) ? "PA" : "PG";
                    float dx = gp.x - localGlobalPos.x;
                    float dz = gp.z - localGlobalPos.z;
                    playerPositions.Add(new Vector2(gp.x, gp.z));
                    items.Add((dx * dx + dz * dz, string.Format(CultureInfo.InvariantCulture, "{0},{1:F0},{2:F0},{3:F0}", tag, gp.x, gp.z, hdg)));
                }
            }
            catch { }

            try
            {
                Vector3 fo = Vector3.zero;
                Type gameWorldType = FindType("Assets.Scripts.GameWorld");
                if (gameWorldType != null)
                {
                    object gw = GetStaticProp(gameWorldType, "Instance");
                    if (gw != null) fo = GetPropV3(gw, "FloatingOriginOffset");
                }

                object ts = GetPropObj(_cachedAircraftCore, "TargetingSystem");
                if (ts != null)
                {
                    if (GetPropObj(ts, "Targets") is IEnumerable targets)
                    {
                        foreach (object tgt in targets)
                        {
                            if (tgt == null || GetPropBool(tgt, "IsDead")) continue;
                            object ttObj = GetPropObj(tgt, "TargetType");
                            string tt = ttObj != null ? ttObj.ToString() : "";
                            if (tt == "None" || tt == "Laser" || tt == "Information") continue;

                            Vector3 tp = GetPropV3(tgt, "Position");
                            float gx = tp.x + fo.x;
                            float gz = tp.z + fo.z;

                            bool isDupPlayer = false;
                            for (int i = 0; i < playerPositions.Count; i++)
                            {
                                float pdx = playerPositions[i].x - gx;
                                float pdz = playerPositions[i].y - gz;
                                if (pdx * pdx + pdz * pdz < 900f) { isDupPlayer = true; break; }
                            }
                            if (isDupPlayer) continue;

                            Vector3 vel = GetPropV3(tgt, "Velocity");
                            float hdg = (vel.x * vel.x + vel.z * vel.z > 1f)
                                ? ((Mathf.Atan2(vel.x, vel.z) * 57.29578f + 360f) % 360f)
                                : 0f;

                            string tag = "G";
                            if (tt == "Air") tag = "A";
                            else if (tt == "AirAndGround") tag = (vel.magnitude > 18f) ? "A" : "G";

                            float dx = gx - localGlobalPos.x;
                            float dz = gz - localGlobalPos.z;
                            items.Add((dx * dx + dz * dz, string.Format(CultureInfo.InvariantCulture, "{0},{1:F0},{2:F0},{3:F0}", tag, gx, gz, hdg)));
                        }
                    }
                }
            }
            catch { }

            if (items.Count == 0) return "";
            items.Sort((a, b) => a.dist2.CompareTo(b.dist2));
            int limit = Math.Min(16, items.Count);
            var sb = new StringBuilder(limit * 24);
            for (int i = 0; i < limit; i++)
            {
                if (i > 0) sb.Append(';');
                sb.Append(items[i].text);
            }
            return sb.ToString();
        }

        private static Type FindType(string fullName)
        {
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                var t = asm.GetType(fullName, false);
                if (t != null) return t;
            }
            return null;
        }

        private static object GetStaticProp(Type t, string propName)
        {
            var p = t.GetProperty(propName, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
            if (p != null) return p.GetValue(null, null);
            var f = t.GetField(propName, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
            return f?.GetValue(null);
        }

        private static string FmtF(float v) => v.ToString("F3", CultureInfo.InvariantCulture);
        private static string FmtF2(float v) => v.ToString("F3", CultureInfo.InvariantCulture);
        private static string FmtV3(Vector3 v) => string.Format(CultureInfo.InvariantCulture, "{0:F3},{1:F3},{2:F3}", v.x, v.y, v.z);
        private static string FmtV3P(Vector3 v) => string.Format(CultureInfo.InvariantCulture, "{0:F3},{1:F3},{2:F3}", v.x, v.y, v.z);

        private void FindLocalAircraft()
        {
            try
            {
                List<Component> list = Resources.FindObjectsOfTypeAll<Component>()
                    .Where(c => c != null && c.GetType().FullName == "Assets.Scripts.Multiplayer.NetworkAircraftScript")
                    .ToList();

                foreach (Component item in list)
                {
                    if (item != null && item.gameObject != null && item.gameObject.name.Contains("LocalPlayer"))
                    {
                        PropertyInfo prop = item.GetType().GetProperty("AircraftScript");
                        if (prop != null)
                        {
                            Component ac = prop.GetValue(item, null) as Component;
                            if (ac != null)
                            {
                                _cachedAircraftCore = ac;
                                _cachedName = item.gameObject.name;
                                _cachedRigidbody = _cachedAircraftCore.GetComponentInParent<Rigidbody>();
                                _memberCache.Clear();
                                return;
                            }
                        }
                    }
                }

                // Fallback singleplayer si NetworkAircraftScript no está presente
                var single = Resources.FindObjectsOfTypeAll<Component>()
                    .FirstOrDefault(c => c != null && c.GetType().FullName == "Assets.Scripts.Craft.AircraftScript" && GetPropBool(c, "IsPrimaryLocalPlayer"));
                if (single != null)
                {
                    _cachedAircraftCore = single;
                    _cachedName = single.gameObject != null ? single.gameObject.name : "LocalAircraft";
                    _cachedRigidbody = _cachedAircraftCore.GetComponentInParent<Rigidbody>();
                    _memberCache.Clear();
                }
            }
            catch { }
        }

        private MemberInfo GetCachedMember(object target, string name)
        {
            if (target == null) return null;
            Type type = target.GetType();
            string key = type.FullName + "." + name;
            if (!_memberCache.TryGetValue(key, out MemberInfo value))
            {
                value = (MemberInfo)type.GetProperty(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)
                     ?? (MemberInfo)type.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                _memberCache[key] = value;
            }
            return value;
        }

        private static object GetMemberValue(MemberInfo m, object target)
        {
            if (m is PropertyInfo pi) return pi.GetValue(target, null);
            if (m is FieldInfo fi) return fi.GetValue(target);
            return null;
        }

        private float GetPropF(object target, string name)
        {
            try
            {
                MemberInfo m = GetCachedMember(target, name);
                if (m != null)
                {
                    object v = GetMemberValue(m, target);
                    if (v != null) return Convert.ToSingle(v, CultureInfo.InvariantCulture);
                }
            }
            catch { }
            return 0f;
        }

        private Vector2 GetPropV2(object target, string name)
        {
            try
            {
                MemberInfo m = GetCachedMember(target, name);
                if (m != null)
                {
                    object v = GetMemberValue(m, target);
                    if (v is Vector2 vec) return vec;
                }
            }
            catch { }
            return Vector2.zero;
        }

        private Vector3 GetPropV3(object target, string name)
        {
            try
            {
                MemberInfo m = GetCachedMember(target, name);
                if (m != null)
                {
                    object v = GetMemberValue(m, target);
                    if (v is Vector3 vec) return vec;
                }
            }
            catch { }
            return Vector3.zero;
        }

        private object GetPropObj(object target, string name)
        {
            try
            {
                MemberInfo m = GetCachedMember(target, name);
                if (m != null) return GetMemberValue(m, target);
            }
            catch { }
            return null;
        }

        private bool GetPropBool(object target, string name)
        {
            try
            {
                MemberInfo m = GetCachedMember(target, name);
                if (m != null)
                {
                    object v = GetMemberValue(m, target);
                    if (v != null) return Convert.ToBoolean(v, CultureInfo.InvariantCulture);
                }
            }
            catch { }
            return false;
        }

        private void DestroyCamResources()
        {
            _camReadbackPending = false;
            try { if (_cam != null) _cam.targetTexture = null; } catch { }
            try { if (_camRt != null) { _camRt.Release(); Destroy(_camRt); } } catch { }
            try { if (_camObj != null) Destroy(_camObj); } catch { }
            _cam = null;
            _camRt = null;
            _camObj = null;
        }

        private static void SetMemberVal(object target, string name, object val)
        {
            if (target == null) return;
            try
            {
                Type t = target.GetType();
                PropertyInfo pi = t.GetProperty(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (pi != null && pi.CanWrite) { pi.SetValue(target, val, null); return; }
                FieldInfo fi = t.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (fi != null) fi.SetValue(target, val);
            }
            catch { }
        }

        private void EnsureCamResources()
        {
            if (_camObj == null)
            {
                _camObj = new GameObject("NethTelemetry_PlayerCam");
                _camObj.hideFlags = HideFlags.HideAndDontSave;
                DontDestroyOnLoad(_camObj);
                _cam = _camObj.AddComponent<Camera>();
                _cam.enabled = false;
                _cam.fieldOfView = 60f;
                _cam.nearClipPlane = 0.6f;
                _cam.farClipPlane = 4000f;
                _cam.allowHDR = false;
                _cam.allowMSAA = false;
                _cam.allowDynamicResolution = false;
                _cam.useOcclusionCulling = true;

                try
                {
                    Type uacdType = FindType("UnityEngine.Rendering.Universal.UniversalAdditionalCameraData");
                    if (uacdType != null)
                    {
                        Component uacd = _camObj.GetComponent(uacdType) ?? _camObj.AddComponent(uacdType);
                        if (uacd != null)
                        {
                            SetMemberVal(uacd, "renderShadows", false);
                            SetMemberVal(uacd, "renderPostProcessing", false);
                            SetMemberVal(uacd, "allowXRRendering", false);
                            SetMemberVal(uacd, "allowHDROutput", false);
                        }
                    }
                }
                catch { }
            }
            if (_camRt == null)
            {
                _camRt = new RenderTexture(CAM_W, CAM_H, 16, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
                _camRt.Create();
                _cam.targetTexture = _camRt;
            }
        }

        private void PollCameraCommands()
        {
            if (_cmdClient == null) return;
            try
            {
                while (_cmdClient.Available > 0)
                {
                    IPEndPoint any = new IPEndPoint(IPAddress.Any, 0);
                    byte[] raw = _cmdClient.Receive(ref any);
                    string msg = Encoding.UTF8.GetString(raw).Trim();
                    if (msg.StartsWith("CAM:", StringComparison.Ordinal))
                    {
                        string[] parts = msg.Substring(4).Split(',');
                        int on = (parts.Length >= 1 && int.TryParse(parts[0], out int a)) ? a : 0;
                        int ply = (parts.Length >= 2 && int.TryParse(parts[1], out int b)) ? b : _camPlayerIdx;
                        int pov = (parts.Length >= 3 && int.TryParse(parts[2], out int c)) ? c : _camPovMode;
                        _camPlayerIdx = Math.Max(0, ply);
                        _camPovMode = Math.Max(0, Math.Min(15, pov));
                        _camActiveUntil = (on != 0) ? (Time.time + 3.5f) : 0f;
                    }
                }
            }
            catch { }
        }

        private string GetPropStr(object target, string name)
        {
            try
            {
                MemberInfo m = GetCachedMember(target, name);
                if (m != null)
                {
                    object v = GetMemberValue(m, target);
                    if (v is string s && !string.IsNullOrWhiteSpace(s)) return s.Trim();
                }
            }
            catch { }
            return null;
        }

        private static string ExtractPlayerLabel(Component netComp, Component ac, int fallbackIdx)
        {
            if (netComp != null)
            {
                foreach (string prop in new[] { "PlayerName", "DisplayName", "UserName", "NickName", "Name" })
                {
                    // Avoid reflection ambiguity if gameObject name is better
                    PropertyInfo pi = netComp.GetType().GetProperty(prop, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                    if (pi != null)
                    {
                        try
                        {
                            string s = pi.GetValue(netComp, null) as string;
                            if (!string.IsNullOrWhiteSpace(s)) return CleanLabel(s);
                        }
                        catch { }
                    }
                }
                if (netComp.gameObject != null && !string.IsNullOrWhiteSpace(netComp.gameObject.name))
                {
                    string gn = netComp.gameObject.name.Replace("(Clone)", "").Replace("NetworkAircraft", "").Trim('_', ' ');
                    if (!string.IsNullOrWhiteSpace(gn)) return CleanLabel(gn);
                }
            }
            if (ac != null && ac.gameObject != null && !string.IsNullOrWhiteSpace(ac.gameObject.name))
            {
                return CleanLabel(ac.gameObject.name);
            }
            return "Jugador " + (fallbackIdx + 1);
        }

        private static string CleanLabel(string s)
        {
            var sb = new StringBuilder(20);
            foreach (char ch in s)
            {
                if (ch >= 32 && ch < 127 && ch != ',' && ch != '\n' && ch != '\r')
                {
                    sb.Append(ch);
                    if (sb.Length >= 20) break;
                }
            }
            return sb.Length > 0 ? sb.ToString() : "Jugador";
        }

        private static void WriteU16(byte[] buf, int off, ushort v)
        {
            buf[off] = (byte)(v & 0xFF);
            buf[off + 1] = (byte)(v >> 8);
        }

        private static void WriteI16(byte[] buf, int off, int v)
        {
            short s = (short)Math.Max(-32768, Math.Min(32767, v));
            buf[off] = (byte)(s & 0xFF);
            buf[off + 1] = (byte)((s >> 8) & 0xFF);
        }

        private static void WriteI32(byte[] buf, int off, int v)
        {
            buf[off] = (byte)(v & 0xFF);
            buf[off + 1] = (byte)((v >> 8) & 0xFF);
            buf[off + 2] = (byte)((v >> 16) & 0xFF);
            buf[off + 3] = (byte)((v >> 24) & 0xFF);
        }

        private struct CraftCameraInfo
        {
            public string Label;
            public Vector3 Position;
            public Quaternion Rotation;
            public float Fov;
            public float NearClip;
            public int InstanceId;
        }

        private (Vector3 basePos, Quaternion rot) ResolveAircraftPose(Component targetAc)
        {
            Transform comTr = GetPropObj(targetAc, "OrientedCenterOfMassRigidBodies") as Transform;
            Vector3 acPos = GetPropV3(targetAc, "Position");
            Rigidbody childRb = targetAc.GetComponentInChildren<Rigidbody>();
            Vector3 basePos = (acPos.sqrMagnitude > 0.001f)
                ? acPos
                : (comTr != null ? comTr.position : (childRb != null ? childRb.worldCenterOfMass : targetAc.transform.position));
            Quaternion rot = (comTr != null)
                ? comTr.rotation
                : (childRb != null ? childRb.rotation : targetAc.transform.rotation);
            return (basePos, rot);
        }

        private bool TryExtractCraftCamera(Component comp, bool detachedVehicle, out CraftCameraInfo info, out bool isCockpit, out bool isTgp)
        {
            info = default;
            isCockpit = false;
            isTgp = false;
            if (comp == null) return false;
            string fullName = comp.GetType().FullName;
            if (fullName == "Assets.Scripts.Craft.Parts.Modifiers.CameraVantageScript")
            {
                object data = GetPropObj(comp, "Data");
                string camName = (data != null ? GetPropStr(data, "Name") : null) ?? "";
                object vmObj = GetPropObj(comp, "ViewMode") ?? (data != null ? GetPropObj(data, "ViewMode") : null);
                string vm = vmObj != null ? vmObj.ToString() : "";

                Transform vTr = (GetPropObj(comp, "TransformToTrack") as Transform) ?? comp.transform;
                if (vTr == null) return false;

                Vector3 fpv = GetPropV3(comp, "FirstPersonVantagePosition");
                Vector3 pos;
                if (fpv.sqrMagnitude > 0.0001f && Vector3.Distance(fpv, vTr.position) < 25f)
                {
                    pos = fpv;
                }
                else
                {
                    Vector3 off = (data != null) ? GetPropV3(data, "Offset") : Vector3.zero;
                    float upOff = (data != null) ? GetPropF(data, "UpOffset") : 0f;
                    pos = vTr.TransformPoint(off) + vTr.up * upOff;
                }

                Quaternion q = vTr.rotation;
                Vector3 viewRot = GetPropV3(comp, "ViewRotation");
                if (viewRot.sqrMagnitude > 0.01f)
                {
                    q = q * Quaternion.Euler(viewRot);
                }
                pos += q * Vector3.forward * 0.15f;

                isCockpit = vm == "FirstPerson" || camName.IndexOf("Cockpit", StringComparison.OrdinalIgnoreCase) >= 0;
                string lbl = string.IsNullOrWhiteSpace(camName) ? (isCockpit ? "CABINA" : "Camera") : camName.Trim();
                if (detachedVehicle && !isCockpit && !lbl.StartsWith("V2", StringComparison.OrdinalIgnoreCase))
                {
                    lbl = "V2 " + lbl;
                }
                info = new CraftCameraInfo
                {
                    Label = lbl,
                    Position = pos,
                    Rotation = q,
                    Fov = 60f,
                    NearClip = 0.25f,
                    InstanceId = comp.GetInstanceID()
                };
                return true;
            }
            if (fullName == "Assets.Scripts.Craft.Parts.Modifiers.TargetingPodScript")
            {
                isTgp = true;
                string tgpName = GetPropStr(comp, "Name") ?? "TGP Pod";
                if (detachedVehicle && !tgpName.StartsWith("V2", StringComparison.OrdinalIgnoreCase))
                {
                    tgpName = "V2 " + tgpName;
                }
                Transform lens = (GetPropObj(comp, "_podCameraMesh") as Transform) ?? comp.transform;
                if (lens == null) return false;
                float tgpFov = GetPropF(comp, "Fov");
                info = new CraftCameraInfo
                {
                    Label = tgpName,
                    Position = lens.position + lens.forward * 0.15f,
                    Rotation = lens.rotation,
                    Fov = Mathf.Clamp(tgpFov > 1f ? tgpFov : 35f, 8f, 65f),
                    NearClip = 0.25f,
                    InstanceId = comp.GetInstanceID()
                };
                return true;
            }
            return false;
        }

        private (CraftCameraInfo? cockpitCam, List<CraftCameraInfo> customCams) DiscoverAircraftCameras(Component targetAc, bool includeSceneLocalVehicles)
        {
            CraftCameraInfo? cockpitCam = null;
            var customVantages = new List<CraftCameraInfo>();
            var tgpList = new List<CraftCameraInfo>();
            var seenIds = new HashSet<int>();
            try
            {
                foreach (Component comp in targetAc.GetComponentsInChildren<Component>(true))
                {
                    if (comp == null || !seenIds.Add(comp.GetInstanceID())) continue;
                    if (!TryExtractCraftCamera(comp, false, out CraftCameraInfo info, out bool isCockpit, out bool isTgp)) continue;
                    if (isCockpit)
                    {
                        if (!cockpitCam.HasValue) cockpitCam = info;
                    }
                    else if (isTgp)
                    {
                        tgpList.Add(info);
                    }
                    else
                    {
                        customVantages.Add(info);
                    }
                }

                if (includeSceneLocalVehicles)
                {
                    Type acType = FindType("Assets.Scripts.Craft.AircraftScript");
                    foreach (Component comp in Resources.FindObjectsOfTypeAll<Component>())
                    {
                        if (comp == null || !seenIds.Add(comp.GetInstanceID())) continue;
                        string fn = comp.GetType().FullName;
                        if (fn != "Assets.Scripts.Craft.Parts.Modifiers.CameraVantageScript"
                            && fn != "Assets.Scripts.Craft.Parts.Modifiers.TargetingPodScript")
                        {
                            continue;
                        }
                        if (comp.gameObject == null || !comp.gameObject.scene.IsValid() || !comp.gameObject.activeInHierarchy) continue;

                        if (acType != null)
                        {
                            Component parentAc = comp.GetComponentInParent(acType);
                            if (parentAc != null && parentAc != targetAc && GetPropBool(parentAc, "RemoteAircraft")) continue;
                        }
                        bool detached = !comp.transform.IsChildOf(targetAc.transform);
                        if (!TryExtractCraftCamera(comp, detached, out CraftCameraInfo info, out bool isCockpit, out bool isTgp)) continue;
                        if (isCockpit)
                        {
                            if (!cockpitCam.HasValue && !detached) cockpitCam = info;
                        }
                        else if (isTgp)
                        {
                            tgpList.Add(info);
                        }
                        else
                        {
                            customVantages.Add(info);
                        }
                    }
                }
            }
            catch { }

            customVantages.Sort((a, b) =>
            {
                int cmp = string.Compare(a.Label, b.Label, StringComparison.OrdinalIgnoreCase);
                return cmp != 0 ? cmp : a.InstanceId.CompareTo(b.InstanceId);
            });
            tgpList.Sort((a, b) =>
            {
                int cmp = string.Compare(a.Label, b.Label, StringComparison.OrdinalIgnoreCase);
                return cmp != 0 ? cmp : a.InstanceId.CompareTo(b.InstanceId);
            });

            var result = new List<CraftCameraInfo>(8);
            int camSeq = 1;
            foreach (var c in customVantages)
            {
                if (result.Count >= 8) break;
                var item = c;
                if (item.Label == "Camera") item.Label = "Cam " + camSeq;
                else if (item.Label == "V2 Camera") item.Label = "V2 Cam " + camSeq;
                camSeq++;
                result.Add(item);
            }
            foreach (var t in tgpList)
            {
                if (result.Count >= 8) break;
                result.Add(t);
            }
            return (cockpitCam, result);
        }

        private Camera ResolveGameMainCamera()
        {
            if (Camera.main != null) return Camera.main;
            try
            {
                Type cmType = FindType("Assets.Scripts.Flight.Cameras.CameraManagerScript");
                if (cmType != null)
                {
                    object inst = GetStaticProp(cmType, "Instance");
                    if (inst != null && GetPropObj(inst, "MainCamera") is Camera mc) return mc;
                }
            }
            catch { }
            return null;
        }

        private static string FormatCamDisplayName(string baseLabel, string viewLabel)
        {
            string b = (baseLabel ?? "AVION").Trim();
            string v = (viewLabel ?? "").Trim();
            if (b.Length > 10 && !string.IsNullOrEmpty(v))
            {
                b = b.Substring(0, 10).TrimEnd();
            }
            return string.IsNullOrEmpty(v) ? CleanLabel(b) : CleanLabel(b + ": " + v);
        }

        private void UpdatePlayerCamera(float now, Vector3 localGlobalPos)
        {
            if (now - _lastCamTime < 0.095f) return;
            _lastCamTime = now;

            if (now >= _nextNetScan)
            {
                _nextNetScan = now + 1.0f;
                try
                {
                    _remoteNetAircrafts.Clear();
                    foreach (Component c in Resources.FindObjectsOfTypeAll<Component>())
                    {
                        if (c != null && c.GetType().FullName == "Assets.Scripts.Multiplayer.NetworkAircraftScript")
                        {
                            _remoteNetAircrafts.Add(c);
                        }
                    }
                }
                catch { }
            }

            var remoteList = new List<(int id, Component netComp, Component ac)>();
            foreach (Component netComp in _remoteNetAircrafts)
            {
                if (netComp == null) continue;
                Component ac = GetPropObj(netComp, "AircraftScript") as Component;
                if (ac == null || ac == _cachedAircraftCore) continue;
                if (netComp.gameObject != null && netComp.gameObject.name.Contains("LocalPlayer")) continue;
                remoteList.Add((netComp.GetInstanceID(), netComp, ac));
            }
            remoteList.Sort((a, b) => a.id.CompareTo(b.id));

            if (_cachedAircraftCore == null && remoteList.Count == 0) return;

            int plyTotal = 1 + remoteList.Count;
            int plyIdx = ((_camPlayerIdx % plyTotal) + plyTotal) % plyTotal;
            Component targetAc = _cachedAircraftCore;
            string baseLabel = "MI AVION";
            float distM = 0f;
            bool isLocalTarget = true;

            if (plyIdx > 0 && (plyIdx - 1) < remoteList.Count)
            {
                Component targetNet = remoteList[plyIdx - 1].netComp;
                targetAc = remoteList[plyIdx - 1].ac;
                baseLabel = ExtractPlayerLabel(targetNet, targetAc, plyIdx - 1);
                isLocalTarget = false;
            }
            else if (targetAc == null && remoteList.Count > 0)
            {
                targetAc = remoteList[0].ac;
                baseLabel = ExtractPlayerLabel(remoteList[0].netComp, targetAc, 0);
                isLocalTarget = false;
            }

            if (targetAc == null) return;

            Vector3 tgtGlobal = GetPropV3(targetAc, "GlobalPosition");
            if (!isLocalTarget)
            {
                distM = Vector3.Distance(tgtGlobal, localGlobalPos);
            }

            var (basePos, rot) = ResolveAircraftPose(targetAc);

            float spdKmh = GetPropF(targetAc, "IAS") * 3.6f;
            float altM = GetPropF(targetAc, "Altitude");
            float hdg = GetPropF(targetAc, "Heading");
            float pitch = GetPropF(targetAc, "PitchAngle");
            float roll = GetPropF(targetAc, "RollAngle");

            var (cockpitCam, customCams) = DiscoverAircraftCameras(targetAc, isLocalTarget);
            int totalViews = Math.Min(15, 3 + customCams.Count + 2);
            bool isMapView = false;
            bool isPfdView = false;
            int povId;
            int selView = 0;

            if (_camPovMode == 14)
            {
                isMapView = true;
                povId = 14;
            }
            else if (_camPovMode == 15)
            {
                isPfdView = true;
                povId = 15;
            }
            else
            {
                selView = ((_camPovMode % totalViews) + totalViews) % totalViews;
                isMapView = (selView == totalViews - 2);
                isPfdView = (selView == totalViews - 1);
                povId = isMapView ? 14 : (isPfdView ? 15 : selView);
            }
            int packedPov = ((totalViews & 0x0F) << 4) | (povId & 0x0F);

            string viewLabel;
            Vector3 camPos = basePos;
            Quaternion camRot = rot;
            float camFov = 60f;
            float camNear = 0.6f;

            if (isMapView)
            {
                viewLabel = "MAPA";
            }
            else if (isPfdView)
            {
                viewLabel = "PFD";
            }
            else if (selView == 0)
            {
                viewLabel = "ORBIT";
                Vector3 fwd = rot * Vector3.forward;
                Vector3 horFwd = new Vector3(fwd.x, 0f, fwd.z);
                horFwd = (horFwd.sqrMagnitude > 0.001f) ? horFwd.normalized : Vector3.forward;
                camPos = basePos - horFwd * 14f + Vector3.up * 4.2f;
                camRot = Quaternion.LookRotation(basePos - camPos, Vector3.up);
            }
            else if (selView == 1)
            {
                viewLabel = "COLA";
                camPos = basePos + rot * new Vector3(0f, 3.8f, -13.5f);
                Vector3 lookPt = basePos + rot * new Vector3(0f, 1.0f, 2.0f);
                camRot = Quaternion.LookRotation(lookPt - camPos, rot * Vector3.up);
            }
            else if (selView == 2)
            {
                viewLabel = "CABINA";
                if (cockpitCam.HasValue)
                {
                    camPos = cockpitCam.Value.Position;
                    camRot = cockpitCam.Value.Rotation;
                    camNear = 0.25f;
                }
                else
                {
                    camPos = basePos + rot * new Vector3(0f, 1.7f, 3.2f);
                    camRot = rot;
                    camNear = 0.4f;
                }
            }
            else
            {
                int k = selView - 3;
                CraftCameraInfo info = customCams[k];
                viewLabel = info.Label;
                camPos = info.Position;
                camRot = info.Rotation;
                camFov = info.Fov;
                camNear = info.NearClip;
            }

            _camFrameId++;
            string displayName = FormatCamDisplayName(baseLabel, viewLabel);
            byte[] nameBytes = Encoding.ASCII.GetBytes(displayName);
            int nameLen = Math.Min(20, nameBytes.Length);

            if (isMapView)
            {
                byte[] mapExtra = new byte[8];
                WriteI32(mapExtra, 0, Mathf.RoundToInt(tgtGlobal.x));
                WriteI32(mapExtra, 4, Mathf.RoundToInt(tgtGlobal.z));
                SendCamChunk(_camFrameId, 0, 0, 0, 0, plyIdx, plyTotal, packedPov, spdKmh, altM, hdg, pitch, roll, distM, nameBytes, nameLen, 0, 0, mapExtra);
                return;
            }

            if (isPfdView)
            {
                SendCamChunk(_camFrameId, 0, 0, 0, 0, plyIdx, plyTotal, packedPov, spdKmh, altM, hdg, pitch, roll, distM, nameBytes, nameLen, 0, 0);
                return;
            }

            if (_camReadbackPending && (now - _camReadbackStartTime) < 1.5f) return;
            _camReadbackPending = false;

            try
            {
                EnsureCamResources();
                Camera mainCam = ResolveGameMainCamera();
                if (mainCam != null)
                {
                    _cam.cullingMask = mainCam.cullingMask;
                    _cam.clearFlags = mainCam.clearFlags;
                    _cam.backgroundColor = mainCam.backgroundColor;
                }

                _cam.fieldOfView = camFov;
                _cam.nearClipPlane = camNear;
                _camObj.transform.position = camPos;
                _camObj.transform.rotation = camRot;

                float prevShadowDist = QualitySettings.shadowDistance;
                QualitySettings.shadowDistance = 0f;
                try
                {
                    _cam.Render();
                }
                finally
                {
                    QualitySettings.shadowDistance = prevShadowDist;
                }

                ushort fid = _camFrameId;
                int cPlyIdx = plyIdx;
                int cPlyTotal = plyTotal;
                int cPackedPov = packedPov;
                float cSpd = spdKmh;
                float cAlt = altM;
                float cHdg = hdg;
                float cPitch = pitch;
                float cRoll = roll;
                float cDist = distM;
                byte[] cNameBytes = nameBytes;
                int cNameLen = nameLen;

                _camReadbackPending = true;
                _camReadbackStartTime = now;

                AsyncGPUReadback.Request(_camRt, 0, TextureFormat.RGBA32, req =>
                {
                    _camReadbackPending = false;
                    if (req.hasError) return;
                    try
                    {
                        NativeArray<Color32> px = req.GetData<Color32>(0);
                        if (!px.IsCreated || px.Length < CAM_W * CAM_H) return;
                        int p = 0;
                        int minL = 255;
                        int maxL = 0;
                        for (int y = 0; y < CAM_H; y++)
                        {
                            int rowBase = (CAM_H - 1 - y) * CAM_W;
                            for (int x = 0; x < CAM_W; x++)
                            {
                                Color32 c = px[rowBase + x];
                                byte lum = (byte)((77 * c.r + 150 * c.g + 29 * c.b) >> 8);
                                _camGray8[p++] = lum;
                                if (lum < minL) minL = lum;
                                if (lum > maxL) maxL = lum;
                            }
                        }

                        int lo = Math.Min(minL, 80);
                        int hi = Math.Max(maxL, 175);
                        if (hi > lo + 20)
                        {
                            int span = hi - lo;
                            int totalPx = CAM_W * CAM_H;
                            for (int i = 0; i < totalPx; i++)
                            {
                                int v = ((_camGray8[i] - lo) * 255) / span;
                                _camGray8[i] = (byte)(v < 0 ? 0 : (v > 255 ? 255 : v));
                            }
                        }

                        for (int ch = 0; ch < 2; ch++)
                        {
                            SendCamChunk(
                                fid, ch, 2, CAM_W, CAM_H,
                                cPlyIdx, cPlyTotal, cPackedPov,
                                cSpd, cAlt, cHdg, cPitch, cRoll, cDist,
                                cNameBytes, cNameLen,
                                ch * CAM_CHUNK_BYTES, CAM_CHUNK_BYTES
                            );
                        }
                    }
                    catch { }
                });
            }
            catch (Exception ex)
            {
                _camReadbackPending = false;
                if (now >= _nextCamErrLog)
                {
                    _nextCamErrLog = now + 5.0f;
                    Logger.LogWarning("Cam render error: " + ex.Message);
                }
            }
        }

        private void SendCamChunk(
            ushort frameId, int chunkIdx, int totalChunks, int w, int h,
            int plyIdx, int plyTotal, int pov,
            float spdKmh, float altM, float hdg, float pitch, float roll, float distM,
            byte[] nameBytes, int nameLen, int srcOff, int chunkLen, byte[] customPayload = null)
        {
            if (_udpClient == null || _camEndPoint == null) return;
            _camPacketBuf[0] = (byte)'S';
            _camPacketBuf[1] = (byte)'P';
            _camPacketBuf[2] = (byte)'2';
            _camPacketBuf[3] = (byte)'G';
            WriteU16(_camPacketBuf, 4, frameId);
            _camPacketBuf[6] = (byte)chunkIdx;
            _camPacketBuf[7] = (byte)totalChunks;
            WriteU16(_camPacketBuf, 8, (ushort)w);
            WriteU16(_camPacketBuf, 10, (ushort)h);
            _camPacketBuf[12] = (byte)plyIdx;
            _camPacketBuf[13] = (byte)plyTotal;
            _camPacketBuf[14] = (byte)pov;
            _camPacketBuf[15] = (byte)nameLen;
            WriteI16(_camPacketBuf, 16, Mathf.RoundToInt(spdKmh));
            WriteI16(_camPacketBuf, 18, Mathf.RoundToInt(altM));
            WriteI16(_camPacketBuf, 20, ((Mathf.RoundToInt(hdg) % 360) + 360) % 360);
            WriteI16(_camPacketBuf, 22, Mathf.RoundToInt(pitch * 10f));
            WriteI16(_camPacketBuf, 24, Mathf.RoundToInt(roll * 10f));
            WriteI32(_camPacketBuf, 26, Mathf.RoundToInt(distM));
            if (nameLen > 0)
            {
                Buffer.BlockCopy(nameBytes, 0, _camPacketBuf, 30, nameLen);
            }
            int extraLen = 0;
            if (customPayload != null && customPayload.Length > 0)
            {
                extraLen = customPayload.Length;
                Buffer.BlockCopy(customPayload, 0, _camPacketBuf, 30 + nameLen, extraLen);
            }
            else if (chunkLen > 0)
            {
                extraLen = chunkLen;
                Buffer.BlockCopy(_camGray8, srcOff, _camPacketBuf, 30 + nameLen, chunkLen);
            }
            try
            {
                _udpClient.Send(_camPacketBuf, 30 + nameLen + extraLen, _camEndPoint);
            }
            catch { }
        }

        private void SendUdp(string line)
        {
            if (_udpClient == null) return;
            try
            {
                byte[] bytes = Encoding.UTF8.GetBytes(line);
                _udpClient.Send(bytes, bytes.Length, _remoteEndPoint);
            }
            catch { }
        }
    }
}
