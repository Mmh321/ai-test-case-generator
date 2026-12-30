-- AI 测试用例生成助手启动器
-- 双击编译后的 .app 即可，无终端窗口
-- 若服务未启动则后台拉起，若已启动直接打开浏览器

on run
    -- 通过 .app 自身位置动态定位项目目录，别人拿到放在哪里都能用
    set myPath to POSIX path of (path to me)
    set appFolder to do shell script "dirname " & quoted form of myPath
    set projectPath to appFolder & "/ai-test-case-generator"

    -- 项目目录不存在就提示
    set dirCheck to do shell script "test -d " & quoted form of projectPath & " && echo OK || echo MISSING"
    if dirCheck is "MISSING" then
        display dialog "未找到 ai-test-case-generator 文件夹。请把「AI测试助手.app」和「ai-test-case-generator」文件夹放在同一目录下。" buttons {"好的"} default button 1 with icon stop
        return
    end if

    set logFile to "/tmp/ai-test-case-generator.log"

    -- 检查 8501 端口是否已有服务监听
    set portCheck to do shell script "lsof -nP -iTCP:8501 -sTCP:LISTEN 2>/dev/null | wc -l | tr -d ' '"

    if (portCheck as integer) is 0 then
        -- 后台启动 Streamlit，日志写入 /tmp，不显示终端
        do shell script "cd " & quoted form of projectPath & " && nohup ./start.sh > " & logFile & " 2>&1 &"
        -- 等待 Streamlit 启动完成
        -- 首次启动需要装依赖，最多等 120 秒
        set maxWait to 120
        set waited to 0
        repeat while waited < maxWait
            delay 3
            set waited to waited + 3
            set portCheck to do shell script "lsof -nP -iTCP:8501 -sTCP:LISTEN 2>/dev/null | wc -l | tr -d ' '"
            if (portCheck as integer) is not 0 then
                exit repeat
            end if
        end repeat
        if (portCheck as integer) is 0 then
            display dialog "启动超时，请查看日志：" & logFile buttons {"好的"} default button 1 with icon stop
            return
        end if
    end if

    -- 用默认浏览器打开页面
    open location "http://localhost:8501"
end run
