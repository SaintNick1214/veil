Name:           odrm-local
Version:        6.2.0
Release:        1
Summary:        Local VEIL encoder, restore and signed HTTP origin
License:        LicenseRef-VEIL-Personal-1.0
URL:            https://github.com/SaintNick1214/veil
BuildArch:      noarch
Requires:       python3 >= 3.10
Requires:       python3-cryptography >= 42

%description
Local ODRB v2 owner tools and read-only object service. No automatic services.

%package -n odrm-watch
Summary:        Static VEIL Watch page

%description -n odrm-watch
Self-hosted browser player with all dependencies vendored.

%install
mkdir -p %{buildroot}
cp -R /cli/usr %{buildroot}/
cp -R /site/usr %{buildroot}/

%files
/usr/bin/odrm
/usr/bin/veil-media
/usr/lib/odrm

%files -n odrm-watch
/usr/share/odrm-watch
