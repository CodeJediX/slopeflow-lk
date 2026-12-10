using System;
using System.IO;
using System.IO.Compression;
using System.Windows.Forms;
using System.Diagnostics;

internal static class WindowsInstaller
{
    [STAThread]
    private static int Main(string[] args)
    {
        string directory = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "SlopeFlow LK", "Host", "2.4.0");
        bool quiet = false;
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "--quiet") quiet = true;
            else if (args[i] == "--directory" && i + 1 < args.Length) directory = args[++i];
            else return 2;
        }
        string staging = null;
        string payload = null;
        try
        {
            directory = Path.GetFullPath(directory);
            string parent = Path.GetDirectoryName(directory);
            string executable = Path.Combine(directory, "SlopeFlowLK.exe");
            if (!File.Exists(executable))
            {
                Directory.CreateDirectory(parent);
                string id = Guid.NewGuid().ToString("N");
                staging = Path.Combine(parent, ".install-" + id);
                payload = Path.Combine(parent, ".install-" + id + ".zip");
                Directory.CreateDirectory(staging);
                ExtractPayload(payload, staging);
                if (!File.Exists(Path.Combine(staging, "SlopeFlowLK.exe")))
                    throw new IOException("Host program is missing.");
                Directory.Move(staging, directory);
                staging = null;
            }
            if (!quiet)
            {
                DialogResult result = MessageBox.Show("Installed to " + directory + "\n\nOpen SlopeFlow LK?",
                    "SlopeFlow LK", MessageBoxButtons.YesNo, MessageBoxIcon.Information);
                if (result == DialogResult.Yes)
                    Process.Start(new ProcessStartInfo(executable) { WorkingDirectory = directory });
            }
            return 0;
        }
        catch (Exception error)
        {
            if (!quiet) MessageBox.Show(error.Message, "SlopeFlow LK installation failed");
            return 1;
        }
        finally
        {
            if (payload != null && File.Exists(payload)) File.Delete(payload);
            if (staging != null && Directory.Exists(staging)) Directory.Delete(staging, recursive: true);
        }
    }

    private static void ExtractPayload(string payload, string directory)
    {
        using (FileStream installer = File.OpenRead(Application.ExecutablePath))
        {
            installer.Seek(-8, SeekOrigin.End);
            long length = new BinaryReader(installer).ReadInt64();
            long start = installer.Length - length - 8;
            if (length <= 0 || start < 1024) throw new InvalidDataException("Installer payload is incomplete.");
            installer.Position = start;
            byte[] buffer = new byte[1024 * 1024];
            using (FileStream target = new FileStream(payload, FileMode.CreateNew))
            {
                while (length > 0)
                {
                    int size = installer.Read(buffer, 0, (int)Math.Min(length, buffer.Length));
                    if (size == 0) throw new EndOfStreamException();
                    target.Write(buffer, 0, size);
                    length -= size;
                }
            }
        }
        string prefix = directory.TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        using (ZipArchive archive = ZipFile.OpenRead(payload))
        {
            foreach (ZipArchiveEntry entry in archive.Entries)
            {
                string destination = Path.GetFullPath(Path.Combine(directory, entry.FullName));
                if (!destination.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("Invalid installer entry.");
                if (entry.Name.Length == 0) Directory.CreateDirectory(destination);
                else
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(destination));
                    entry.ExtractToFile(destination, overwrite: false);
                }
            }
        }
    }
}
