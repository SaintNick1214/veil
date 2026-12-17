# SPDX-License-Identifier: GPL-3.0-only
# Compile against the same assemblies used in the disposable server test.
FROM jellyfin/jellyfin@sha256:6d819e9ab067efcf712993b23455cc100ee5585919bb297ea5a109ac00cb626e AS jellyfin
FROM mcr.microsoft.com/dotnet/sdk@sha256:1dfdb27e9c2c345cb598925ccf6b13719ecfebea8467bd4745c23a3c108cdf84 AS build
ENV DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
WORKDIR /src
COPY --from=jellyfin /jellyfin/MediaBrowser.*.dll /api/
COPY OdrmWatch.csproj Watch.cs ./
RUN --network=none dotnet build -c Release -p:ApiDirectory=/api -o /output
FROM scratch AS plugin
COPY --from=build /output/Jellyfin.Plugin.OdrmWatch.dll /
COPY LICENSE README.md /
COPY LICENSE README.md Dockerfile OdrmWatch.csproj Watch.cs build.py /source/
