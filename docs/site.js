(() => {
  const ua = navigator.userAgent;
  let platform;
  if (/Windows/i.test(ua)) platform = "windows";
  else if (/Macintosh/i.test(ua) && !/iPad|iPhone|iPod/i.test(ua)) platform = "macos";
  else if (/Linux/i.test(ua) && !/Android|CrOS/i.test(ua)) platform = "linux";

  if (platform) {
    const card = document.getElementById(platform);
    card.classList.add("detected");
    const label = { linux: "Linux", macos: "macOS", windows: "Windows" }[platform];
    document.getElementById("platform-hint").textContent =
      `Your browser suggests ${label}; verify the OS and architecture before downloading. All platforms are listed below.`;
  }
})();
