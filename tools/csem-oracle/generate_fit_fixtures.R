# Membuat golden fixture model fit (SRMR, d_ULS, d_G, Chi², NFI) dari paket R cSEM.
#
# cSEM hanya dipakai sebagai acuan kebenaran (oracle) di pengujian, tidak di produksi.
# seminr tidak menghitung model fit, sehingga dipakai cSEM.
#
# Pemakaian (dari akar repo):
#   Rscript tools/csem-oracle/generate_fit_fixtures.R packages/engine/tests/fixtures
#
# Catatan: cSEM menghitung d_G dengan logaritma basis 10; fixture menyimpan nilai cSEM apa
# adanya, dan pengujian mengubahnya ke logaritma natural (Dijkstra & Henseler, 2015).

suppressMessages({
  library(cSEM)
  library(jsonlite)
})

args <- commandArgs(trailingOnly = TRUE)
out_dir <- if (length(args) >= 1) args[1] else "packages/engine/tests/fixtures"

data <- read.csv(file.path(out_dir, "mobi_ecsi.csv"))

measures <- function(res) {
  one <- function(sat) {
    list(
      srmr = calculateSRMR(res, .saturated = sat),
      d_uls = calculateDL(res, .saturated = sat),
      d_g_log10 = calculateDG(res, .saturated = sat),
      chi2 = calculateChiSquare(res, .saturated = sat),
      d_ml = calculateDML(res, .saturated = sat)
    )
  }
  list(
    saturated = one(TRUE),
    estimated = one(FALSE),
    nfi_estimated = calculateNFI(res),
    path_coef = res$Estimates$Path_estimates,
    n = nrow(data)
  )
}

base <- "
Expectation =~ CUEX1 + CUEX2 + CUEX3
Quality =~ PERQ1 + PERQ2 + PERQ3 + PERQ4 + PERQ5 + PERQ6 + PERQ7
Value =~ PERV1 + PERV2
Satisfaction =~ CUSA1 + CUSA2 + CUSA3
Complaints =~ CUSCO
Loyalty =~ CUSL1 + CUSL2 + CUSL3
Expectation ~ Image
Quality ~ Expectation
Value ~ Expectation + Quality
Satisfaction ~ Image + Expectation + Quality + Value
Complaints ~ Satisfaction
Loyalty ~ Image + Satisfaction + Complaints
"
cases <- list(
  list(name = "reflective", syntax = paste0("Image =~ IMAG1 + IMAG2 + IMAG3 + IMAG4 + IMAG5", base)),
  list(name = "image_formative", syntax = paste0("Image <~ IMAG1 + IMAG2 + IMAG3 + IMAG4 + IMAG5", base))
)

out <- list(cSEM_version = as.character(packageVersion("cSEM")), cases = list())
for (cs in cases) {
  for (plsc in c(FALSE, TRUE)) {
    res <- csem(data, cs$syntax, .disattenuate = plsc, .tolerance = 1e-12, .iter_max = 1000)
    key <- paste0(cs$name, if (plsc) "_plsc" else "")
    out$cases[[key]] <- c(list(syntax = cs$syntax, consistent = plsc), measures(res))
  }
}
writeLines(toJSON(out, auto_unbox = TRUE, digits = NA, pretty = TRUE),
           file.path(out_dir, "mobi_model_fit.json"))
cat("ok\n")
