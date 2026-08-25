# External Distribution Checklist

The developer-built application bundles in this repository are intended for
internal evaluation. This checklist is a release gate, not legal advice.

Before distributing a Windows, macOS, or Linux bundle outside the organization:

1. Record the exact Python, PySide6, Shiboken6, Qt, and PyInstaller versions and
   inventory every library and plugin in that platform's final archive. Start
   with the artifact's `BUILD_MANIFEST.json`, but verify the actual archive.
2. Reconcile that inventory against Qt's version-matched SBOM/third-party
   attribution data. Ship every applicable copyright notice and license text,
   including notices for code embedded in Qt modules and image-format plugins.
3. Provide recipients with the exact corresponding PySide/Shiboken and Qt
   sources used by the binaries, plus any build changes and required relinking
   material, through a distribution-controlled method that satisfies the
   chosen LGPL/GPL source-delivery option. Upstream project links in
   `THIRD_PARTY_NOTICES.md` identify sources but are not, alone, that offer.
4. Keep Qt/PySide shared libraries replaceable and do not impose terms that
   prohibit reverse engineering for debugging modifications to those libraries.
5. Have the release owner or counsel approve the completed license inventory
   and source-delivery mechanism.
6. Identify and approve the Python runtime's distributor, redistribution terms,
   and embedded third-party notices. In particular, do not externally ship a
   developer-machine Apple/Xcode Python framework without that review; prefer
   an organization-approved redistributable CPython build.
7. Sign/notarize each platform artifact with the organization's trusted release
   credentials; the CI and local developer builds are not production-signed.

Do not label an artifact as externally release-ready until every applicable
item above is complete.
