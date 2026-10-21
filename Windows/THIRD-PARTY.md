# Third-party components

- .NET 8 runtime: Microsoft, MIT and third-party notices distributed with runtime.
- Tesseract .NET wrapper 5.2.0: Copyright 2012–2022 Charles Weld, Apache-2.0; includes InteropDotNet (Copyright 2014 Andrey Akinshin, MIT). https://github.com/charlesw/tesseract
- Tesseract OCR and Leptonica native libraries supplied by the Tesseract NuGet package, their respective Apache-2.0 and BSD licenses. https://github.com/tesseract-ocr/tesseract and https://github.com/DanBloomberg/leptonica
- Portuguese trained data: tesseract-ocr/tessdata_fast commit 87416418657359cb625c412a48b6e1d6d41c29bd, Apache-2.0; SHA-256 c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb.
- Microsoft Visual C++ runtime: app-local redistributable files from Visual Studio 2022, redistributed under Microsoft Visual Studio license terms. https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files

The Windows port changes no upstream OCR engine/model code. The build includes the upstream Tesseract and trained-data license texts.
