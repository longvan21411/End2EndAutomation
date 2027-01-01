FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY CatalogApi.csproj Program.cs ./
RUN dotnet publish -c Release -o /out

FROM mcr.microsoft.com/dotnet/aspnet:10.0
WORKDIR /app
COPY --from=build /out .
USER $APP_UID
HEALTHCHECK --interval=20s --timeout=5s --start-period=10s --retries=3 \
  CMD ["dotnet", "CatalogApi.dll", "--health-check"]
ENTRYPOINT ["dotnet", "CatalogApi.dll"]
