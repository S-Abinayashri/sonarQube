# SLM Bug Fixing Experiment - Complete Documentation

## 📋 Overview

This document describes the complete experiment comparing BASE model vs SFT (Supervised Fine-Tuned) model for automated Java bug fixing using SonarQube analysis.

---

## 🎯 Objective

Compare the performance of:
- **BASE Model**: `qwen2.5-coder:7b-instruct` (general-purpose coding model)
- **SFT Model**: `haijava-surgeon-v2-q4:latest` (fine-tuned for Java bug fixing)

---

## 🔧 Models Used

| Model | Type | Quantization | Size | Parameters |
|-------|------|--------------|------|------------|
| `qwen2.5-coder:7b-instruct` | BASE | Q4_K_M (4-bit) | 4.7 GB | 7.6B |
| `haijava-surgeon-v2-q4:latest` | SFT | Q4_K_M (4-bit) | 4.7 GB | 7.6B |

**Note**: Both models use the same quantization level (Q4_K_M), so quantization is NOT a factor in performance differences.

---

## 📊 Experiment Setup

### Dataset
- **Project**: WebGoat (OWASP vulnerable web application)
- **Total Bugs**: 35 bugs detected by SonarQube
- **Bug Types**: Resource leaks, SQL injection vulnerabilities, cryptographic issues, etc.

### Tools
- **SonarQube**: Version 9.9.8 (running on http://localhost:9001)
- **Ollama**: Local LLM inference server (http://localhost:11434)
- **Maven**: Build tool for Java compilation
- **Java**: Version 21

### Scripts
1. `step1_fetch_issues.py` - Fetches bugs from SonarQube and saves to `sonar_issues.json`
2. `step2_fix_with_slm_SIMPLE_PROMPT.py` - Applies SLM fixes using simple prompt format
3. `config.json` - Configuration file for model selection

---

## 🧪 Experiment Process

### Step 1: Fetch Bugs from SonarQube
```bash
python3 step1_fetch_issues.py
```
- Connects to SonarQube server
- Fetches all bugs for the project
- Saves to `sonar_issues.json` (35 bugs)

### Step 2: Apply SLM Fixes
```bash
# Configure model in config.json
python3 step2_fix_with_slm_SIMPLE_PROMPT.py
```
- Reads bugs from `sonar_issues.json`
- For each bug:
  1. Extracts code block around buggy line
  2. Sends to SLM with simple prompt
  3. Replaces code with SLM's fix
- Saves results to `fix_results_SIMPLE_PROMPT.json`

### Step 3: Run SonarQube Analysis
```bash
./mvnw sonar:sonar \
  -Dsonar.projectKey=trainprompt-[MODEL] \
  -Dsonar.projectName="WebGoat - [MODEL] Simple Prompt" \
  -Dsonar.host.url=http://localhost:9001 \
  -Dsonar.login=admin \
  -Dsonar.password=Abinaya@2003 \
  -Dsonar.sources=src/main/java \
  -Dsonar.java.source=21
```
- Analyzes fixed code
- Reports bugs remaining and parse errors
- Creates dashboard at http://localhost:9001

---

## 🔑 Key Discovery: Prompt Format Matters

### Initial Problem
The SFT model was performing WORSE than the BASE model when using a complex prompt format.

### Root Cause
**Prompt Format Mismatch**:
- SFT model was trained with: `"Fix the buggy Java code:\n{buggy_code}"`
- But inference was using complex multi-line prompts with detailed instructions

### Solution
Created `step2_fix_with_slm_SIMPLE_PROMPT.py` using the simple prompt format matching SFT training.

---

## 📈 Results

### Final Comparison (Simple Prompt)

| Metric | BASE Model | SFT Model | Difference |
|--------|------------|-----------|------------|
| **Bugs Remaining** | 21 / 35 | 20 / 35 | SFT -1 bug ✅ |
| **Bugs Fixed** | 14 / 35 | 15 / 35 | SFT +1 bug ✅ |
| **Success Rate** | 40.0% | 42.9% | SFT +2.9% |
| **Parse Errors** | 4 files | 5 files | BASE -1 error ✅ |

### Parse Errors by Model

**BASE Model (4 parse errors)**:
1. `SqlInjectionLesson8.java` - Line 81: Syntax error on token "else"
2. `ImageServlet.java` - Line 21: Syntax error on token ";"
3. `SqlInjectionLesson9.java` - Line 114: Syntax error on token "ResultSet"
4. `SqlInjectionLesson10.java` - Line 95: Syntax error on token "}"

**SFT Model (5 parse errors)**:
1. `SqlInjectionLesson8.java` - Missing `}`
2. `ImageServlet.java` - Syntax error on token `;`
3. `SqlInjectionLesson10.java` - Missing `}`
4. `HashingAssignment.java` - Missing `}`
5. `SqlInjectionChallenge.java` - Extra `}`

---

## 💡 Key Findings

### 1. SFT Model Barely Outperforms BASE Model
- SFT fixed only **1 more bug** than BASE (15 vs 14)
- But SFT introduced **1 more parse error** (5 vs 4)
- **Net benefit of SFT is minimal (~3% improvement)**

### 2. Simple Prompt Did NOT Significantly Improve SFT
- Expected: SFT should significantly outperform BASE with matching prompt
- Reality: SFT ≈ BASE (only 2.9% better success rate)
- **Conclusion**: Prompt format was NOT the main issue

### 3. Both Models Have Low Success Rates
- BASE: 40.0% success rate
- SFT: 42.9% success rate
- **Both models struggle with complex bug fixing**

### 4. Quantization is NOT the Issue
- Both models use Q4_K_M (4-bit) quantization
- Same size (4.7 GB) and parameters (7.6B)
- Performance difference is due to SFT training quality, not quantization

---

## 🤔 Why Did SFT Underperform?

### Possible Reasons:

1. **Poor SFT Training Data**
   - Training data may not match the bug types in WebGoat
   - Training data quality was low
   - Not enough training examples

2. **Overfitting During SFT**
   - Model memorized training examples
   - Doesn't generalize to new bugs
   - Lost some general coding knowledge

3. **Training Methodology Issues**
   - Learning rate too high (catastrophic forgetting)
   - Not enough training epochs
   - Poor hyperparameter tuning

4. **Code Extraction Issues**
   - Current script extracts limited context (5-20 lines)
   - Doesn't extract complete methods
   - Missing class context and imports

---

## 🔧 How the Script Works

### Code Extraction Process

1. **Find Bug Location**: Get file path and line number from SonarQube
2. **Extract Code Block**:
   - For single-line bugs: Extract method containing the bug
   - For multi-line bugs: Extract the entire affected region
   - Uses simple line-based extraction (not AST-based)
3. **Build Prompt**: Create simple prompt matching SFT training format
4. **Query SLM**: Send prompt to Ollama API
5. **Replace Code**: Replace extracted lines with SLM's response
6. **Save Results**: Log success/failure to JSON file

### Prompt Format (Simple)

```
Fix the buggy Java code:
{code_block}

Return ONLY the fixed code block above. Do not include imports, class declarations, or any extra code. Return ONLY the fixed version of the code block shown above.
```

### Configuration (config.json)

```json
{
  "sonarqube": {
    "url": "http://localhost:9001",
    "project_key": "trainprompt",
    "username": "admin",
    "password": "Abinaya@2003"
  },
  "ollama": {
    "model_name": "qwen2.5-coder:7b-instruct",
    "timeout": 120
  }
}
```

---

## 🚀 How to Run the Experiment

### Prerequisites
```bash
# 1. Start SonarQube server
# 2. Start Ollama server
ollama serve

# 3. Pull models
ollama pull qwen2.5-coder:7b-instruct
ollama pull haijava-surgeon-v2-q4:latest
```

### Run Experiment for BASE Model
```bash
# 1. Configure BASE model
# Edit config.json: "model_name": "qwen2.5-coder:7b-instruct"

# 2. Revert code to original state
git checkout .

# 3. Fetch bugs
python3 step1_fetch_issues.py

# 4. Apply fixes
python3 step2_fix_with_slm_SIMPLE_PROMPT.py

# 5. Run SonarQube analysis
./mvnw sonar:sonar \
  -Dsonar.projectKey=trainprompt-BASE \
  -Dsonar.projectName="WebGoat - BASE Simple Prompt" \
  -Dsonar.host.url=http://localhost:9001 \
  -Dsonar.login=admin \
  -Dsonar.password=Abinaya@2003 \
  -Dsonar.sources=src/main/java \
  -Dsonar.java.source=21

# 6. View results
# Open: http://localhost:9001/dashboard?id=trainprompt-BASE
```

### Run Experiment for SFT Model
```bash
# 1. Configure SFT model
# Edit config.json: "model_name": "haijava-surgeon-v2-q4:latest"

# 2. Revert code to original state
git checkout .

# 3. Apply fixes
python3 step2_fix_with_slm_SIMPLE_PROMPT.py

# 4. Run SonarQube analysis
./mvnw sonar:sonar \
  -Dsonar.projectKey=trainprompt-SFT \
  -Dsonar.projectName="WebGoat - SFT Simple Prompt" \
  -Dsonar.host.url=http://localhost:9001 \
  -Dsonar.login=admin \
  -Dsonar.password=Abinaya@2003 \
  -Dsonar.sources=src/main/java \
  -Dsonar.java.source=21

# 5. View results
# Open: http://localhost:9001/dashboard?id=trainprompt-SFT
```

---

## 📁 Files in This Experiment

### Essential Scripts
- `step1_fetch_issues.py` - Fetch bugs from SonarQube
- `step2_fix_with_slm_SIMPLE_PROMPT.py` - Apply SLM fixes with simple prompt
- `config.json` - Configuration file

### Data Files
- `sonar_issues.json` - Bugs fetched from SonarQube (35 bugs)
- `fix_results_SIMPLE_PROMPT.json` - Results from SLM fixes

### Documentation
- `SLM_BUG_FIXING_EXPERIMENT.md` - This file (complete documentation)

---

## 🎯 Conclusions

### Main Findings

1. **SFT Model Shows Minimal Improvement**
   - Only 2.9% better success rate than BASE model
   - Expected much larger improvement from fine-tuning
   - **Conclusion**: SFT training was not very effective

2. **Prompt Format Matters, But Not Enough**
   - Simple prompt improved SFT from 6 to 5 parse errors
   - But didn't significantly improve bug-fixing success rate
   - **Conclusion**: Prompt format is important but not the main issue

3. **Both Models Struggle with Complex Bugs**
   - ~40% success rate is too low for production use
   - Both models introduce parse errors (syntax mistakes)
   - **Conclusion**: Current approach needs improvement

4. **Quantization is Not the Bottleneck**
   - Both models use same Q4_K_M quantization
   - FP16 might improve by 5-10% but won't solve fundamental issues
   - **Conclusion**: Focus on better approaches, not just higher precision

### Recommendations

1. **Improve Code Extraction**
   - Use AST (Abstract Syntax Tree) parsing instead of line-based extraction
   - Extract complete methods with full context
   - Include class context and imports

2. **Add Validation and Feedback Loops**
   - Validate syntax before applying fixes
   - Compile code after each fix
   - Retry with error feedback if fix fails

3. **Consider Agentic Framework**
   - Use multi-agent system with analyzer, coder, and validator agents
   - Implement iterative refinement with feedback
   - Expected improvement: 70-85% success rate

4. **Re-evaluate SFT Training**
   - Review training data quality and coverage
   - Ensure training data matches target bug types
   - Consider using higher quality base model or better training methodology

---

## 🔮 Future Work

### Short-term Improvements
- [ ] Implement AST-based code extraction
- [ ] Add syntax validation before applying fixes
- [ ] Add compilation checking after fixes
- [ ] Implement retry logic with error feedback

### Long-term Improvements
- [ ] Build agentic bug-fixing framework
- [ ] Test with higher precision models (FP16)
- [ ] Evaluate different base models (larger models, different architectures)
- [ ] Improve SFT training with better data and methodology
- [ ] Add unit test generation and validation

---

## 📞 Contact

For questions about this experiment, contact the HAI Intel team.

**Experiment Date**: January 2026
**WebGoat Version**: 2025.4-SNAPSHOT
**SonarQube Version**: 9.9.8


