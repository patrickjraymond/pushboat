class Pushboat < Formula
  desc "Runs coding agents on your Mac and takes issues from ready to merged"
  homepage "https://pushboat.dev/"
  url "@URL@"
  version "@VERSION@"
  sha256 "@SHA@"
  license "MIT"

  depends_on "gh"
  depends_on macos: :sequoia
  # Not the newest one: that takes over the name python3, which is the person's own choice
  depends_on "python@3.14"

  def install
    # Pushboat needs Python and no other package. So its own files are copied, no package tool runs, and nothing is
    # fetched that has no checksum here
    libexec.install "pushboat"
    (bin/"pushboat").write <<~PYTHON
      #!#{Formula["python@3.14"].opt_bin}/python3.14 -I
      import sys
      sys.path.insert(0, "#{opt_libexec}")
      from pushboat.cli import main
      sys.exit(main(sys.argv[1:]))
    PYTHON
    chmod 0755, bin/"pushboat"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/pushboat --version")
    system bin/"pushboat", "demo", "--export", testpath/"demo"
    assert_path_exists testpath/"demo/index.html"
  end
end
