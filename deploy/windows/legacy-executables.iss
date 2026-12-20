[Code]
{ Only retire previously shipped executables in the recorded installation directory.
  The filename alone is not proof of ownership. Leave modified, locked or unknown files intact. }
procedure RemoveKnownExecutable(const Directory, FileName: String; const KnownHashes: TArrayOfString);
var
  Path, Digest: String;
  I: Integer;
begin
  Path := AddBackslash(Directory) + FileName;
  if not FileExists(Path) then
    Exit;
  try
    Digest := GetSHA256OfFile(Path);
  except
    Log('Could not hash previous executable, preserving it: ' + FileName);
    Exit;
  end;
  for I := 0 to GetArrayLength(KnownHashes) - 1 do
    if CompareText(Digest, KnownHashes[I]) = 0 then begin
      if DeleteFile(Path) then
        Log('Removed previous Randopolis executable: ' + FileName)
      else
        Log('Could not remove previous Randopolis executable: ' + FileName);
      Exit;
    end;
  Log('Preserving unrecognized file with retired name: ' + FileName);
end;

procedure RemovePreviousExecutables(const Directory: String);
begin
  { GUI aliases and former debug console distributed before fix 05. }
  RemoveKnownExecutable(Directory, 'RandopolisLauncher.exe', [
    'f8120cdb7af513e998996a429ec8e43f80ac157a4c19758d57cb0766e0de1e27',
    '554a37228d5da03bb7b242749aa2296c7595eb0b96b4d4f82d1151a2e203cf88']);
  RemoveKnownExecutable(Directory, 'ArchipelagoLauncher.exe', [
    'e8b3d1041c76e1f6e11b3749dd0c17b57c40471c07ba64df1026443df115ed5c',
    '7678a5d09e5784c5c4341ff739a3fcaa371beb3fc00d98da1f40eb6827ef817f',
    '981aff0802ed8751077084d2ea4aeed7d550f9b484ca98e061619926556468fd']);
  RemoveKnownExecutable(Directory, 'ArchipelagoLauncherDebug.exe', [
    '89c83844c680b4ba3e5a62e76cee59cfd016d5cbebaa201827f788cd206cfb54',
    'fbfc890262a288e6495ec397ea43f5df87cff390e03bda0f83f983c9260d710f',
    '420bd516abc489a7ecb33c4715b991aa0e94892d5d9bfd4e0a2186640d129647']);

  { Archipelago-prefixed tools and clients supplied through fix 05. }
  RemoveKnownExecutable(Directory, 'ArchipelagoAHITClient.exe', [
    '30337a06d346bd1a914848bd8d8524961f4bb31490cc9aae1de8ff3e0c389758',
    '6e75f73fe7d4062b604fd04aeb6820eaa1d9e66a5f5dc9928dc207c1bb287b53']);
  RemoveKnownExecutable(Directory, 'ArchipelagoAdventureClient.exe', [
    'e04106d679f8f55982e02cf08e30fbd92ca3d30c21a3045dcbaf84529f472454',
    '3aeee293f408cb4c90f4db6f88b524197677c82407e96be56ce0f2f3f69842a4']);
  RemoveKnownExecutable(Directory, 'ArchipelagoBizHawkClient.exe', [
    '002396cdf4eaaf756ef3e546fddc9084e5e729072921ffaa18aa60c51b7d8343',
    '2b4f2980e423c6b71db1fe0b5633250431ca1c1180e2514c4fff4eb4308fbf8c']);
  RemoveKnownExecutable(Directory, 'ArchipelagoChecksFinderClient.exe', [
    '15cf018783bc1655ffab4cccd81f8a55b12c22719b52801d59f5fe5545522011',
    '5f27eb631b3ed9d0d6e03617b25fb7f8655d28d64ac39c132a405f745a489297']);
  RemoveKnownExecutable(Directory, 'ArchipelagoGenerate.exe', [
    '87116d4e9dc8f40af285854808ee0ff68fee329091093c3122c79a27679f773d',
    'b2e91b8f267a33b414599ac19628f912bb28e1031568215822272cd18ed6b657']);
  RemoveKnownExecutable(Directory, 'ArchipelagoLttPAdjuster.exe', [
    '8583a9095af6b4fb118747e07086f6f099298cca50725229c57a203502185e86',
    '5251674b3230b1685b5018518f69e845e23f7b3e1b293fa08a4cf589b734d306']);
  RemoveKnownExecutable(Directory, 'ArchipelagoMMBN3Client.exe', [
    '7362210120da247e153fa6c1b9b7ceabd9221fea28d1d2e8901d3d7dccce6478',
    '321ab65675f597402c62d52b02b558fc20f8da127813b0adc8b1cb23286613c7']);
  RemoveKnownExecutable(Directory, 'ArchipelagoOoTAdjuster.exe', [
    'e8b8831bdf51ef43af15b1890b84191612bc9af2005999c34963705b33bdd68d',
    '0680daf7376fc620235be9e5a314e67a75bad1a8828bee32ab831c8d503eefd4']);
  RemoveKnownExecutable(Directory, 'ArchipelagoOoTClient.exe', [
    '1df18f4d75e699b40954fd13f364a60cf793223327ab4e8020b0d294defaae42',
    'd793833de9ecadfd05449ca84f21c0f2a51268a8aafcea89c3f80c519b2e9be1']);
  RemoveKnownExecutable(Directory, 'ArchipelagoOptionsCreator.exe', [
    '7aa3af94a3572a47865a41632a05b2adefff27f1b0207e70d2b6cb3880af92b2',
    'f7ad8f3303084402a935585f1b1afd2a9be61dabb289977e4c1eb946fd75de91']);
  RemoveKnownExecutable(Directory, 'ArchipelagoSNIClient.exe', [
    '08518a3272ca3e835861cf954f61c56552db31b0fa59096f52714ed8672a2d1b',
    '64e8d8d5f50a8051fce3229dbe61f2e6b0816dc79b2ad54325fb9e85d8313010']);
  RemoveKnownExecutable(Directory, 'ArchipelagoServer.exe', [
    '7cc8499133457547c7f18ff24dfa7f43989950e181d36f59fd006fba0b0809b5',
    '33232178a70aa1af8c9c1fbf83a9b8f91ec73d8647004fb18790ca5317dd775d']);
  RemoveKnownExecutable(Directory, 'ArchipelagoTextClient.exe', [
    'b25265619b48e9f6c304cbe4bd58437dbe81a2124a42e95c42aca2116bbe9ba6',
    '8311c8d85e4f4bf79664778ecb38ac5c0d7ec130e230a0b99b3fb253ef3839b5']);
  RemoveKnownExecutable(Directory, 'ArchipelagoUndertaleClient.exe', [
    '61c73058f49359b3fd43d35f8b6c8822ea4f73b9e24c40fb9ae6eb46ff5944d6',
    'ab410849daa6973367a806f0cbff643a6fa0f8b230d7da607331dfba437c24d7']);
  RemoveKnownExecutable(Directory, 'ArchipelagoZelda1Client.exe', [
    '56c04e360ab9596c6c35574287ad791e7a6043cb96035424a0dca9697321260b',
    '3ec38e6b9d5719f3a44e4516c339d9fbd9d4507531b466cca45a5dbd85a56427']);
  RemoveKnownExecutable(Directory, 'ArchipelagoZillionClient.exe', [
    'e570dc459e6b4635251d7109bc0f70bb773aa95b888e1f76d074ebdfd55853d6',
    '9976499d52a28477dd56cac09cbd6ff314c93a2712528f9e7d58933ffcbe6119']);
end;
