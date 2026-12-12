# Membuat golden fixture dari paket R seminr untuk menguji semweb_engine.
#
# seminr hanya dipakai sebagai acuan kebenaran (oracle) di pengujian,
# tidak pernah dipakai di produksi.
#
# Pemakaian (dari akar repo):
#   Rscript tools/seminr-oracle/generate_fixtures.R packages/engine/tests/fixtures
#
# Kebutuhan: R >= 4.1, paket seminr dan jsonlite.

suppressMessages({
  library(seminr)
  library(jsonlite)
})

args <- commandArgs(trailingOnly = TRUE)
out_dir <- if (length(args) >= 1) args[1] else "packages/engine/tests/fixtures"
dir.create(out_dir, showWarnings = FALSE, recursive = TRUE)

mat_to_list <- function(m) {
  # matriks bernama -> list(rows, cols, values) agar mudah dibaca dari Python
  list(rows = rownames(m), cols = colnames(m), values = unname(as.matrix(m)))
}

make_fixture <- function(name, data, mm, sm, syntax, missing_value = NA, nboot = 0,
                         consistent = FALSE) {
  model <- suppressMessages(suppressWarnings(
    estimate_pls(data = data, measurement_model = mm, structural_model = sm,
                 missing_value = missing_value)
  ))
  s <- suppressMessages(suppressWarnings(summary(model)))

  constructs <- model$constructs
  rel <- s$reliability
  htmt <- unclass(s$validity$htmt)
  fl <- unclass(s$validity$fl_criteria)

  result <- list(
    name = name,
    seminr_version = as.character(packageVersion("seminr")),
    syntax = syntax,
    missing_value = missing_value,
    consistent = consistent,
    iterations = model$iterations,
    outer_weights = mat_to_list(model$outer_weights),
    outer_loadings = mat_to_list(model$outer_loadings),
    path_coef = mat_to_list(model$path_coef),
    r_squared = mat_to_list(model$rSquared),
    reliability = mat_to_list(unclass(rel)[, c("alpha", "rhoC", "AVE", "rhoA"), drop = FALSE]),
    htmt = mat_to_list(htmt),
    fornell_larcker = mat_to_list(fl),
    construct_scores_head = mat_to_list(head(model$construct_scores, 5)),
    formative = as.list(constructs[sapply(constructs, function(c) seminr:::is_mode_B(model$mmMatrix, c))]),
    f_square = mat_to_list(unclass(s$fSquare)),
    vif_items = lapply(s$validity$vif_items, function(v) as.list(v)),
    vif_antecedents = lapply(s$vif_antecedents, function(v) as.list(v)),
    total_effects = mat_to_list(unclass(s$total_effects)),
    total_indirect_effects = mat_to_list(unclass(s$total_indirect_effects))
  )

  data_vars <- unique(c(model$mmVariables, model$first_stage_model$mmVariables))
  data_vars <- data_vars[data_vars %in% names(data)]  # tanpa indikator buatan interaksi
  write.csv(data[, data_vars], file.path(out_dir, paste0(name, ".csv")),
            row.names = FALSE)
  write_json(result, file.path(out_dir, paste0(name, ".json")),
             digits = NA, auto_unbox = TRUE, pretty = TRUE, na = "null")
  cat("Fixture ditulis:", name, "\n")
}

# 1. Corporate Reputation (Hair et al., PLS-SEM primer), model sederhana,
#    dengan nilai hilang berkode -99 (menguji mean replacement).
corp_mm <- constructs(
  composite("COMP", multi_items("comp_", 1:3)),
  composite("LIKE", multi_items("like_", 1:3)),
  composite("CUSA", single_item("cusa")),
  composite("CUSL", multi_items("cusl_", 1:3))
)
corp_sm <- relationships(
  paths(from = c("COMP", "LIKE"), to = c("CUSA", "CUSL")),
  paths(from = "CUSA", to = "CUSL")
)
corp_syntax <- paste(
  "COMP =~ comp_1 + comp_2 + comp_3",
  "LIKE =~ like_1 + like_2 + like_3",
  "CUSA =~ cusa",
  "CUSL =~ cusl_1 + cusl_2 + cusl_3",
  "CUSA ~ COMP + LIKE",
  "CUSL ~ COMP + LIKE + CUSA",
  sep = "\n"
)
make_fixture("corp_rep_simple", corp_rep_data, corp_mm, corp_sm, corp_syntax,
             missing_value = -99)

# 2. Model ECSI (data mobi), 7 konstruk reflektif.
mobi_mm <- constructs(
  composite("Image",        multi_items("IMAG", 1:5)),
  composite("Expectation",  multi_items("CUEX", 1:3)),
  composite("Quality",      multi_items("PERQ", 1:7)),
  composite("Value",        multi_items("PERV", 1:2)),
  composite("Satisfaction", multi_items("CUSA", 1:3)),
  composite("Complaints",   single_item("CUSCO")),
  composite("Loyalty",      multi_items("CUSL", 1:3))
)
mobi_sm <- relationships(
  paths(from = "Image",        to = c("Expectation", "Satisfaction", "Loyalty")),
  paths(from = "Expectation",  to = c("Quality", "Value", "Satisfaction")),
  paths(from = "Quality",      to = c("Value", "Satisfaction")),
  paths(from = "Value",        to = c("Satisfaction")),
  paths(from = "Satisfaction", to = c("Complaints", "Loyalty")),
  paths(from = "Complaints",   to = "Loyalty")
)
mobi_syntax <- paste(
  "Image =~ IMAG1 + IMAG2 + IMAG3 + IMAG4 + IMAG5",
  "Expectation =~ CUEX1 + CUEX2 + CUEX3",
  "Quality =~ PERQ1 + PERQ2 + PERQ3 + PERQ4 + PERQ5 + PERQ6 + PERQ7",
  "Value =~ PERV1 + PERV2",
  "Satisfaction =~ CUSA1 + CUSA2 + CUSA3",
  "Complaints =~ CUSCO",
  "Loyalty =~ CUSL1 + CUSL2 + CUSL3",
  "Expectation ~ Image",
  "Quality ~ Expectation",
  "Value ~ Expectation + Quality",
  "Satisfaction ~ Image + Expectation + Quality + Value",
  "Complaints ~ Satisfaction",
  "Loyalty ~ Image + Satisfaction + Complaints",
  sep = "\n"
)
make_fixture("mobi_ecsi", mobi, mobi_mm, mobi_sm, mobi_syntax)

# 3. Corporate Reputation lengkap (Hair et al.): QUAL, PERF, CSOR, ATTR formatif (Mode B).
corp_full_mm <- constructs(
  composite("QUAL", multi_items("qual_", 1:8), weights = mode_B),
  composite("PERF", multi_items("perf_", 1:5), weights = mode_B),
  composite("CSOR", multi_items("csor_", 1:5), weights = mode_B),
  composite("ATTR", multi_items("attr_", 1:3), weights = mode_B),
  composite("COMP", multi_items("comp_", 1:3)),
  composite("LIKE", multi_items("like_", 1:3)),
  composite("CUSA", single_item("cusa")),
  composite("CUSL", multi_items("cusl_", 1:3))
)
corp_full_sm <- relationships(
  paths(from = c("QUAL", "PERF", "CSOR", "ATTR"), to = c("COMP", "LIKE")),
  paths(from = c("COMP", "LIKE"), to = c("CUSA", "CUSL")),
  paths(from = "CUSA", to = "CUSL")
)
corp_full_syntax <- paste(
  "QUAL <~ qual_1 + qual_2 + qual_3 + qual_4 + qual_5 + qual_6 + qual_7 + qual_8",
  "PERF <~ perf_1 + perf_2 + perf_3 + perf_4 + perf_5",
  "CSOR <~ csor_1 + csor_2 + csor_3 + csor_4 + csor_5",
  "ATTR <~ attr_1 + attr_2 + attr_3",
  "COMP =~ comp_1 + comp_2 + comp_3",
  "LIKE =~ like_1 + like_2 + like_3",
  "CUSA =~ cusa",
  "CUSL =~ cusl_1 + cusl_2 + cusl_3",
  "COMP ~ QUAL + PERF + CSOR + ATTR",
  "LIKE ~ QUAL + PERF + CSOR + ATTR",
  "CUSA ~ COMP + LIKE",
  "CUSL ~ COMP + LIKE + CUSA",
  sep = "\n"
)
make_fixture("corp_rep_formative", corp_rep_data, corp_full_mm, corp_full_sm, corp_full_syntax,
             missing_value = -99)

# 4. Bootstrap acuan (untuk uji statistik, bukan identik): ringkasan path mobi.
set.seed(123)
boot <- suppressMessages(suppressWarnings(
  bootstrap_model(estimate_pls(mobi, mobi_mm, mobi_sm), nboot = 1000, cores = 1, seed = 123)
))
bs <- summary(boot)$bootstrapped_paths
bsum <- summary(boot)
# Efek tidak langsung spesifik (mediasi), dihitung per resampel seperti di SEMWEB.
specific <- list(
  list(from = "Image", through = c("Satisfaction"), to = "Loyalty"),
  list(from = "Expectation", through = c("Satisfaction"), to = "Loyalty"),
  list(from = "Image", through = c("Expectation", "Quality", "Satisfaction"), to = "Loyalty"),
  list(from = "Satisfaction", through = c("Complaints"), to = "Loyalty")
)
spec_rows <- do.call(rbind, lapply(specific, function(x) {
  unclass(specific_effect_significance(boot, from = x$from, through = x$through,
                                       to = x$to, alpha = 0.05))
}))
write_json(list(nboot = 1000, paths = mat_to_list(unclass(bs)),
                total_indirect = mat_to_list(unclass(bsum$bootstrapped_total_indirect_paths)),
                total_paths = mat_to_list(unclass(bsum$bootstrapped_total_paths)),
                specific_indirect = mat_to_list(spec_rows)),
           file.path(out_dir, "mobi_ecsi_bootstrap.json"),
           digits = NA, auto_unbox = TRUE, pretty = TRUE)
cat("Fixture ditulis: mobi_ecsi_bootstrap\n")

# 5. PLSpredict acuan (mobi). Lipatan (fold) dicatat agar SEMWEB bisa memakai pembagian
#    yang sama persis, sehingga RMSE/MAE PLS dan LM bisa dibandingkan dengan toleransi 1e-6.
mobi_model <- suppressMessages(estimate_pls(mobi, mobi_mm, mobi_sm))
pred_fixture <- function(technique, label, seed) {
  n <- nrow(mobi)
  set.seed(seed)
  ord <- sample(n, n, replace = FALSE)
  folds <- cut(seq(1, n), breaks = 10, labels = FALSE)
  fold_of_row <- integer(n)
  fold_of_row[ord] <- folds
  set.seed(seed)
  pred <- suppressMessages(suppressWarnings(
    predict_pls(mobi_model, technique = technique, noFolds = 10)
  ))
  s <- summary(pred)
  list(technique = label, folds = fold_of_row,
       pls_oos = mat_to_list(unclass(s$PLS_out_of_sample)),
       lm_oos = mat_to_list(unclass(s$LM_out_of_sample)),
       pls_pred_head = mat_to_list(head(pred$items$PLS_out_of_sample, 5)))
}
write_json(list(DA = pred_fixture(predict_DA, "DA", 321), EA = pred_fixture(predict_EA, "EA", 654)),
           file.path(out_dir, "mobi_ecsi_predict.json"),
           digits = NA, auto_unbox = TRUE, pretty = TRUE)
cat("Fixture ditulis: mobi_ecsi_predict\n")

# 6. Moderasi (mobi): Expectation memoderasi Image -> Satisfaction, dua metode.
for (m in c("two_stage", "product_indicator")) {
  method_fn <- if (m == "two_stage") two_stage else product_indicator
  mod_mm <- constructs(
    composite("Image",        multi_items("IMAG", 1:5)),
    composite("Expectation",  multi_items("CUEX", 1:3)),
    composite("Value",        multi_items("PERV", 1:2)),
    composite("Satisfaction", multi_items("CUSA", 1:3)),
    interaction_term(iv = "Image", moderator = "Expectation", method = method_fn)
  )
  mod_sm <- relationships(
    paths(from = c("Image", "Expectation", "Value", "Image*Expectation"), to = "Satisfaction")
  )
  mod_syntax <- paste(
    "Image =~ IMAG1 + IMAG2 + IMAG3 + IMAG4 + IMAG5",
    "Expectation =~ CUEX1 + CUEX2 + CUEX3",
    "Value =~ PERV1 + PERV2",
    "Satisfaction =~ CUSA1 + CUSA2 + CUSA3",
    "Satisfaction ~ Image + Expectation + Value + Image*Expectation",
    if (m == "product_indicator") "Image*Expectation := product_indicator" else "",
    sep = "\n"
  )
  make_fixture(paste0("mobi_moderation_", m), mobi, mod_mm, mod_sm, mod_syntax)
}

# 7. Analisis multigrup (mobi): kelompok A = CUEX1 < 8, B = sisanya.
#    Koefisien per kelompok bisa dibandingkan persis; p PLS-MGA Henseler bergantung pada
#    resampel, jadi resampel bootstrap tiap kelompok ikut dicatat agar SEMWEB bisa menghitung
#    ulang p dari resampel yang sama.
mga_data <- mobi
mga_data$kelompok <- ifelse(mobi$CUEX1 < 8, "A", "B")
mga_model <- suppressMessages(estimate_pls(mga_data, mobi_mm, mobi_sm))
cond <- mga_data$kelompok == "A"
mga <- suppressMessages(suppressWarnings(
  estimate_pls_mga(mga_model, cond, nboot = 200, cores = 1, seed = 42)
))
g1 <- suppressMessages(rerun(mga_model, data = mga_model$rawdata[cond, ]))
g2 <- suppressMessages(rerun(mga_model, data = mga_model$rawdata[!cond, ]))
b1 <- suppressMessages(suppressWarnings(bootstrap_model(g1, nboot = 200, cores = 1, seed = 42)))
b2 <- suppressMessages(suppressWarnings(bootstrap_model(g2, nboot = 200, cores = 1, seed = 42)))
mga_tab <- as.data.frame(unclass(mga))
write_json(list(
  syntax = mobi_syntax, group_column = "kelompok", groups = c("A", "B"),
  paths = paste(mga_tab$source, "->", mga_tab$target),
  group1_beta = mga_tab$group1_beta, group2_beta = mga_tab$group2_beta,
  group1_beta_mean = mga_tab$group1_beta_mean, group2_beta_mean = mga_tab$group2_beta_mean,
  pls_mga_p = mga_tab$pls_mga_p,
  boot1 = unname(boot_paths_df(b1)), boot2 = unname(boot_paths_df(b2)),
  group1_r2 = mat_to_list(g1$rSquared), group2_r2 = mat_to_list(g2$rSquared),
  group1_loadings = mat_to_list(g1$outer_loadings)
), file.path(out_dir, "mobi_mga.json"), digits = NA, auto_unbox = TRUE, pretty = TRUE)
write.csv(mga_data[, c(unique(c(mga_model$mmVariables)), "kelompok")],
          file.path(out_dir, "mobi_mga.csv"), row.names = FALSE)
cat("Fixture ditulis: mobi_mga\n")

# 8. Konstruk orde tinggi (mobi), metode dua tahap: Image dan Expectation sebagai dimensi
#    konstruk orde tinggi "Citra", Mode A (reflektif) dan Mode B (formatif).
for (w in c("A", "B")) {
  hoc_mm <- constructs(
    composite("Image",        multi_items("IMAG", 1:5)),
    composite("Expectation",  multi_items("CUEX", 1:3)),
    higher_composite("Citra", c("Image", "Expectation"), method = two_stage,
                     weights = if (w == "A") mode_A else mode_B),
    composite("Quality",      multi_items("PERQ", 1:7)),
    composite("Value",        multi_items("PERV", 1:2)),
    composite("Satisfaction", multi_items("CUSA", 1:3)),
    composite("Loyalty",      multi_items("CUSL", 1:3))
  )
  hoc_sm <- relationships(
    paths(from = "Citra",        to = c("Quality", "Value", "Satisfaction")),
    paths(from = "Quality",      to = c("Value", "Satisfaction")),
    paths(from = "Value",        to = "Satisfaction"),
    paths(from = "Satisfaction", to = "Loyalty")
  )
  hoc_syntax <- paste(
    "Image =~ IMAG1 + IMAG2 + IMAG3 + IMAG4 + IMAG5",
    "Expectation =~ CUEX1 + CUEX2 + CUEX3",
    paste("Citra", if (w == "A") "=~" else "<~", "Image + Expectation"),
    "Quality =~ PERQ1 + PERQ2 + PERQ3 + PERQ4 + PERQ5 + PERQ6 + PERQ7",
    "Value =~ PERV1 + PERV2",
    "Satisfaction =~ CUSA1 + CUSA2 + CUSA3",
    "Loyalty =~ CUSL1 + CUSL2 + CUSL3",
    "Quality ~ Citra",
    "Value ~ Citra + Quality",
    "Satisfaction ~ Citra + Quality + Value",
    "Loyalty ~ Satisfaction",
    sep = "\n"
  )
  make_fixture(paste0("mobi_hoc_mode_", tolower(w)), mobi, hoc_mm, hoc_sm, hoc_syntax)
}

# 9. Consistent PLS (PLSc): konstruk reflektif sebagai common factor (reflective() di seminr).
plsc_mobi_mm <- constructs(
  reflective("Image",        multi_items("IMAG", 1:5)),
  reflective("Expectation",  multi_items("CUEX", 1:3)),
  reflective("Quality",      multi_items("PERQ", 1:7)),
  reflective("Value",        multi_items("PERV", 1:2)),
  reflective("Satisfaction", multi_items("CUSA", 1:3)),
  reflective("Complaints",   single_item("CUSCO")),
  reflective("Loyalty",      multi_items("CUSL", 1:3))
)
make_fixture("mobi_plsc", mobi, plsc_mobi_mm, mobi_sm, mobi_syntax, consistent = TRUE)

plsc_corp_mm <- constructs(
  composite("QUAL", multi_items("qual_", 1:8), weights = mode_B),
  composite("PERF", multi_items("perf_", 1:5), weights = mode_B),
  composite("CSOR", multi_items("csor_", 1:5), weights = mode_B),
  composite("ATTR", multi_items("attr_", 1:3), weights = mode_B),
  reflective("COMP", multi_items("comp_", 1:3)),
  reflective("LIKE", multi_items("like_", 1:3)),
  reflective("CUSA", single_item("cusa")),
  reflective("CUSL", multi_items("cusl_", 1:3))
)
make_fixture("corp_rep_formative_plsc", corp_rep_data, plsc_corp_mm, corp_full_sm,
             corp_full_syntax, missing_value = -99, consistent = TRUE)

plsc_hoc_mm <- constructs(
  reflective("Image",        multi_items("IMAG", 1:5)),
  reflective("Expectation",  multi_items("CUEX", 1:3)),
  higher_composite("Citra", c("Image", "Expectation"), method = two_stage),
  reflective("Quality",      multi_items("PERQ", 1:7)),
  reflective("Value",        multi_items("PERV", 1:2)),
  reflective("Satisfaction", multi_items("CUSA", 1:3)),
  reflective("Loyalty",      multi_items("CUSL", 1:3))
)
make_fixture("mobi_hoc_plsc", mobi, plsc_hoc_mm, hoc_sm, sub("<~", "=~", hoc_syntax, fixed = TRUE),
             consistent = TRUE)
