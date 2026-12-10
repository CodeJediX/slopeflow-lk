module.exports = {
  packagerConfig: { asar: true, executableName: "SlopeFlowLK", icon: "src/renderer/assets/slopeflow" },
  makers: [{
    name: "@electron-forge/maker-squirrel",
    config: { name: "SlopeFlowLK", setupExe: "SlopeFlowLKSetup.exe", setupIcon: "src/renderer/assets/slopeflow.ico" },
  }],
};
