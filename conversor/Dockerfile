FROM mcr.microsoft.com/dotnet/sdk:10.0-alpine AS compilacion
WORKDIR /src
COPY conversor.csproj .
RUN dotnet restore
COPY Program.cs .
RUN dotnet publish -c Release -o /app --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:10.0-alpine
WORKDIR /app
COPY --from=compilacion /app .
ENV ASPNETCORE_HTTP_PORTS=8080
USER $APP_UID
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD wget -qO- http://127.0.0.1:8080/salud || exit 1
ENTRYPOINT ["dotnet", "conversor.dll"]
